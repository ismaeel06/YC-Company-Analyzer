"""
Main Pipeline Orchestrator
Coordinates the entire scraping, analysis, and filtering process
"""

import asyncio
import json
import pandas as pd
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any
import logging

# Import our agents
import sys
sys.path.append(str(Path(__file__).parent.parent))

from agents.scraper.yc_scraper import YCCompanyScraper
from agents.analyzer.alignment_agent import GoalsAlignmentAgent, AlignmentResult

class GoalsAlignmentPipeline:
    def __init__(self, skip_verification: bool = False):
        self.scraper = YCCompanyScraper()
        self.analyzer = GoalsAlignmentAgent()
        self.logger = logging.getLogger(__name__)
        self.skip_verification = skip_verification
        
        # Create data directory
        self.data_dir = Path("data")
        self.data_dir.mkdir(exist_ok=True)
        
    async def run_full_pipeline(self, input_csv_path: str) -> Dict[str, Any]:
        """Run the complete pipeline from CSV input to aligned results"""
        
        self.logger.info("🚀 Starting Goals Alignment Validation Pipeline")
        
        pipeline_results = {
            'start_time': datetime.now().isoformat(),
            'input_file': input_csv_path,
            'stats': {}
        }
        
        try:
            # Step 1: Load and parse input CSV
            self.logger.info("📄 Loading input CSV...")
            company_urls = self._load_input_csv(input_csv_path)
            pipeline_results['stats']['input_companies'] = len(company_urls)
            
            # Step 2: Scrape company data
            self.logger.info(f"🕷️ Scraping {len(company_urls)} companies...")
            scraped_data = await self.scraper.scrape_multiple_companies(company_urls)
            pipeline_results['stats']['successfully_scraped'] = len(scraped_data)
            
            # Save scraped data (JSON for technical reference)
            scraped_file = self.data_dir / f"scraped_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(scraped_file, 'w') as f:
                json.dump(scraped_data, f, indent=2)
            
            # Step 2.5: Create CSV with scraped descriptions for manual verification
            self.logger.info("📋 Creating CSV with scraped descriptions for verification...")
            scraped_csv_file = self.data_dir / f"scraped_descriptions_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            self._generate_scraped_descriptions_csv(scraped_data, scraped_csv_file)
            pipeline_results['scraped_csv'] = str(scraped_csv_file)
            
            self.logger.info(f"✅ Scraped descriptions saved to: {scraped_csv_file}")
            
            # Ask user if they want to continue (unless skipping verification)
            if not self.skip_verification:
                self.logger.info("🔍 Please review the descriptions before continuing with LLM analysis")
                if not self._confirm_continue_analysis():
                    self.logger.info("⏸️  Pipeline paused. Review scraped descriptions and run again to continue.")
                    pipeline_results['status'] = 'paused_for_review'
                    return pipeline_results
            else:
                self.logger.info("⚡ Skipping verification step, continuing with LLM analysis...")
            
            # Step 3: Analyze alignment
            self.logger.info(f"🧠 Analyzing alignment for {len(scraped_data)} companies...")
            analysis_results = await self.analyzer.analyze_multiple_companies(scraped_data)
            pipeline_results['stats']['analyzed_companies'] = len(analysis_results)
            
            # Step 4: Filter aligned companies
            self.logger.info("🎯 Filtering aligned companies...")
            aligned_companies = self.analyzer.filter_aligned_companies(analysis_results)
            pipeline_results['stats']['aligned_companies'] = len(aligned_companies)
            
            # Step 5: Generate outputs
            self.logger.info("📊 Generating output files...")
            output_files = await self._generate_outputs(aligned_companies, scraped_data, analysis_results)
            pipeline_results['output_files'] = output_files
            
            # Step 6: Generate summary report
            summary_report = self._generate_summary_report(analysis_results, aligned_companies)
            pipeline_results['summary'] = summary_report
            
            pipeline_results['end_time'] = datetime.now().isoformat()
            pipeline_results['status'] = 'completed'
            
            self.logger.info("✅ Pipeline completed successfully!")
            self._print_summary(pipeline_results)
            
            return pipeline_results
            
        except Exception as e:
            self.logger.error(f"❌ Pipeline failed: {str(e)}")
            pipeline_results['error'] = str(e)
            pipeline_results['status'] = 'failed'
            return pipeline_results
        
        finally:
            await self.scraper.close()
    
    def _load_input_csv(self, csv_path: str) -> List[str]:
        """Load company URLs from input CSV"""
        df = pd.read_csv(csv_path)
        
        # Find URL column (first column based on your CSV structure)
        url_column = df.columns[0]  # "!py-4 href"
        
        # Extract URLs and clean them
        urls = []
        for url in df[url_column].dropna():
            if url.startswith('http') and 'ycombinator.com/companies/' in url:
                urls.append(url)
        
        self.logger.info(f"Loaded {len(urls)} valid Y Combinator URLs")
        return urls
    
    def _generate_scraped_descriptions_csv(self, scraped_data: List[Dict], output_file: Path):
        """Generate CSV with scraped descriptions for manual verification"""
        
        csv_data = []
        for data in scraped_data:
            row = {
                'company_name': data.get('company_name', 'N/A'),
                'yc_url': data.get('yc_url', ''),
                'website': data.get('links', {}).get('website', ''),
                'yc_batch': data.get('yc_batch', ''),
                'location': data.get('location', ''),
                'categories': ', '.join(data.get('categories', [])),
                'short_description': data.get('short_description', 'N/A'),
                'detailed_description': data.get('detailed_description', 'N/A'),
                'description_length': len(data.get('detailed_description', '')),
                'founders': self._format_founders(data.get('founders', [])),
                'scraping_status': 'Success' if data.get('detailed_description') not in ['N/A', ''] else 'Failed',
                'linkedin': data.get('links', {}).get('linkedin', ''),
                'twitter': data.get('links', {}).get('twitter', ''),
            }
            csv_data.append(row)
        
        # Sort by scraping status (failed first for easy review) then by company name
        csv_data.sort(key=lambda x: (x['scraping_status'] != 'Failed', x['company_name']))
        
        df = pd.DataFrame(csv_data)
        df.to_csv(output_file, index=False)
        
        # Print summary
        total = len(csv_data)
        success = len([row for row in csv_data if row['scraping_status'] == 'Success'])
        failed = total - success
        
        self.logger.info(f"📊 Scraping Summary:")
        self.logger.info(f"   • Total companies: {total}")
        self.logger.info(f"   • Successfully scraped: {success}")
        self.logger.info(f"   • Failed to scrape: {failed}")
        if failed > 0:
            self.logger.warning(f"   ⚠️  {failed} companies had scraping issues - review the CSV")
        
        self.logger.info(f"Generated scraped descriptions CSV: {output_file}")
    
    def _confirm_continue_analysis(self) -> bool:
        """Ask user if they want to continue with LLM analysis after reviewing scraped data"""
        print("\n" + "="*60)
        print("🔍 SCRAPED DATA VERIFICATION")
        print("="*60)
        print("A CSV file has been created with all scraped company descriptions.")
        print("Please review this file to verify the scraping quality before proceeding.")
        print("\nThe CSV includes:")
        print("• Company names and basic info")
        print("• Short descriptions from Y Combinator")
        print("• Detailed descriptions scraped from company pages")
        print("• Description length (to spot issues)")
        print("• Scraping status (Success/Failed)")
        print("\n📁 File location: data/scraped_descriptions_YYYYMMDD_HHMMSS.csv")
        print("="*60)
        
        while True:
            response = input("\nContinue with LLM analysis? (y/n): ").lower().strip()
            if response in ['y', 'yes']:
                return True
            elif response in ['n', 'no']:
                return False
            else:
                print("Please enter 'y' for yes or 'n' for no")
    
    async def _generate_outputs(self, aligned_companies: List[AlignmentResult], 
                               scraped_data: List[Dict], 
                               all_analysis: List[AlignmentResult]) -> Dict[str, str]:
        """Generate all output files"""
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_files = {}
        
        # 1. Generate filtered CSV for marketing team
        csv_file = self.data_dir / f"aligned_companies_{timestamp}.csv"
        self._generate_aligned_csv(aligned_companies, scraped_data, csv_file)
        output_files['aligned_csv'] = str(csv_file)
        
        # 2. Generate detailed JSON report
        json_file = self.data_dir / f"alignment_report_{timestamp}.json"
        self._generate_detailed_report(all_analysis, json_file)
        output_files['detailed_report'] = str(json_file)
        
        # 3. Generate executive summary
        summary_file = self.data_dir / f"executive_summary_{timestamp}.txt"
        self._generate_executive_summary(aligned_companies, all_analysis, summary_file)
        output_files['executive_summary'] = str(summary_file)
        
        return output_files
    
    def _generate_aligned_csv(self, aligned_companies: List[AlignmentResult], 
                             scraped_data: List[Dict], 
                             output_file: Path):
        """Generate CSV of aligned companies for marketing team"""
        
        # Create mapping of company names to scraped data
        scraped_lookup = {data.get('company_name', ''): data for data in scraped_data}
        
        csv_data = []
        for result in aligned_companies:
            company_data = scraped_lookup.get(result.company_name, {})
            
            row = {
                'company_name': result.company_name,
                'alignment_score': result.alignment_score,
                'recommendation': result.recommendation,
                'yc_url': company_data.get('yc_url', ''),
                'website': company_data.get('links', {}).get('website', ''),
                'description': company_data.get('detailed_description', ''),
                'categories': ', '.join(company_data.get('categories', [])),
                'location': company_data.get('location', ''),
                'yc_batch': company_data.get('yc_batch', ''),
                'vision_alignment': result.vision_alignment,
                'product_relevance': result.product_relevance,
                'market_overlap': result.market_overlap,
                'partnership_potential': result.partnership_potential,
                'key_strengths': ' | '.join(result.key_strengths),
                'alignment_reasoning': result.reasoning,
                'linkedin': company_data.get('links', {}).get('linkedin', ''),
                'founders': self._format_founders(company_data.get('founders', [])),
            }
            csv_data.append(row)
        
        df = pd.DataFrame(csv_data)
        df.to_csv(output_file, index=False)
        self.logger.info(f"Generated aligned companies CSV: {output_file}")
    
    def _format_founders(self, founders: List[Dict]) -> str:
        """Format founder information for CSV"""
        if not founders:
            return ""
        
        founder_strings = []
        for founder in founders:
            name = founder.get('name', 'Unknown')
            title = founder.get('title', '')
            founder_str = f"{name} ({title})" if title else name
            founder_strings.append(founder_str)
        
        return " | ".join(founder_strings)
    
    def _generate_detailed_report(self, analysis_results: List[AlignmentResult], output_file: Path):
        """Generate detailed JSON report with all analysis data"""
        
        report_data = {
            'generation_time': datetime.now().isoformat(),
            'total_companies_analyzed': len(analysis_results),
            'alignment_distribution': self._calculate_score_distribution(analysis_results),
            'category_breakdown': self._calculate_category_breakdown(analysis_results),
            'top_companies': [self._result_to_dict(r) for r in analysis_results[:20]],
            'all_results': [self._result_to_dict(r) for r in analysis_results]
        }
        
        with open(output_file, 'w') as f:
            json.dump(report_data, f, indent=2)
        
        self.logger.info(f"Generated detailed report: {output_file}")
    
    def _result_to_dict(self, result: AlignmentResult) -> Dict:
        """Convert AlignmentResult to dictionary"""
        return {
            'company_name': result.company_name,
            'alignment_score': result.alignment_score,
            'vision_alignment': result.vision_alignment,
            'product_relevance': result.product_relevance,
            'market_overlap': result.market_overlap,
            'partnership_potential': result.partnership_potential,
            'reasoning': result.reasoning,
            'key_strengths': result.key_strengths,
            'concerns': result.concerns,
            'recommendation': result.recommendation
        }
    
    def _generate_executive_summary(self, aligned_companies: List[AlignmentResult], 
                                  all_analysis: List[AlignmentResult], 
                                  output_file: Path):
        """Generate executive summary for stakeholders"""
        
        total_companies = len(all_analysis)
        aligned_count = len(aligned_companies)
        avg_score = sum(r.alignment_score for r in all_analysis) / len(all_analysis)
        
        top_companies = aligned_companies[:10]
        
        summary = f"""
GOALS ALIGNMENT VALIDATION - EXECUTIVE SUMMARY
Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

=== OVERVIEW ===
Total Companies Analyzed: {total_companies}
Companies Meeting Alignment Threshold: {aligned_count}
Success Rate: {(aligned_count/total_companies)*100:.1f}%
Average Alignment Score: {avg_score:.1f}/100

=== TOP 10 ALIGNED COMPANIES FOR OUTREACH ===
"""
        
        for i, company in enumerate(top_companies, 1):
            summary += f"""
{i}. {company.company_name}
   Score: {company.alignment_score}/100
   Key Strengths: {', '.join(company.key_strengths[:3])}
   Recommendation: {company.recommendation}
   ---
"""
        
        if aligned_companies:
            summary += f"""
=== ALIGNMENT BREAKDOWN ===
Vision Alignment (avg): {sum(r.vision_alignment for r in aligned_companies)/len(aligned_companies):.1f}/100
Product Relevance (avg): {sum(r.product_relevance for r in aligned_companies)/len(aligned_companies):.1f}/100
Market Overlap (avg): {sum(r.market_overlap for r in aligned_companies)/len(aligned_companies):.1f}/100
Partnership Potential (avg): {sum(r.partnership_potential for r in aligned_companies)/len(aligned_companies):.1f}/100

=== RECOMMENDATIONS ===
1. Prioritize outreach to the top 20 aligned companies
2. Focus on companies with Partnership Potential scores >80
3. Consider companies in B2B and Enterprise categories first
4. Review companies with high Vision Alignment for strategic partnerships

=== NEXT STEPS ===
1. Marketing team should use the generated CSV for outreach campaigns
2. Consider deeper research on top 10 companies before initial contact
3. Prepare partnership proposals for highest-scoring companies
"""
        else:
            summary += """
=== ALIGNMENT BREAKDOWN ===
No companies met the minimum alignment threshold.

=== RECOMMENDATIONS ===
1. Review and potentially adjust the minimum alignment threshold
2. Consider broader search criteria or different company sources
3. Analyze the feedback to improve the alignment criteria

=== NEXT STEPS ===
1. Review the detailed analysis report to understand why companies scored low
2. Consider adjusting the business goals or search parameters
3. Look for companies in related or adjacent markets
"""
        
        with open(output_file, 'w') as f:
            f.write(summary)
        
        self.logger.info(f"Generated executive summary: {output_file}")
    
    def _calculate_score_distribution(self, results: List[AlignmentResult]) -> Dict[str, int]:
        """Calculate distribution of alignment scores"""
        distribution = {
            '90-100': 0, '80-89': 0, '70-79': 0, '60-69': 0, 
            '50-59': 0, '40-49': 0, '30-39': 0, '20-29': 0, 
            '10-19': 0, '0-9': 0
        }
        
        for result in results:
            score = result.alignment_score
            if score >= 90:
                distribution['90-100'] += 1
            elif score >= 80:
                distribution['80-89'] += 1
            elif score >= 70:
                distribution['70-79'] += 1
            elif score >= 60:
                distribution['60-69'] += 1
            elif score >= 50:
                distribution['50-59'] += 1
            elif score >= 40:
                distribution['40-49'] += 1
            elif score >= 30:
                distribution['30-39'] += 1
            elif score >= 20:
                distribution['20-29'] += 1
            elif score >= 10:
                distribution['10-19'] += 1
            else:
                distribution['0-9'] += 1
        
        return distribution
    
    def _calculate_category_breakdown(self, results: List[AlignmentResult]) -> Dict[str, Dict]:
        """Calculate breakdown by recommendation categories"""
        breakdown = {}
        
        for result in results:
            rec = result.recommendation
            if rec not in breakdown:
                breakdown[rec] = {'count': 0, 'avg_score': 0, 'scores': []}
            
            breakdown[rec]['count'] += 1
            breakdown[rec]['scores'].append(result.alignment_score)
        
        # Calculate averages
        for rec in breakdown:
            scores = breakdown[rec]['scores']
            breakdown[rec]['avg_score'] = sum(scores) / len(scores)
            del breakdown[rec]['scores']  # Remove individual scores to keep JSON clean
        
        return breakdown
    
    def _generate_summary_report(self, all_results: List[AlignmentResult], 
                               aligned_results: List[AlignmentResult]) -> Dict:
        """Generate summary statistics"""
        return {
            'total_analyzed': len(all_results),
            'total_aligned': len(aligned_results),
            'success_rate': len(aligned_results) / len(all_results) * 100 if all_results else 0,
            'average_alignment_score': sum(r.alignment_score for r in all_results) / len(all_results) if all_results else 0,
            'top_score': max(r.alignment_score for r in all_results) if all_results else 0,
            'highly_aligned_count': len([r for r in all_results if r.alignment_score >= 80])
        }
    
    def _print_summary(self, pipeline_results: Dict):
        """Print pipeline summary to console"""
        print("\n" + "="*60)
        print("🎯 GOALS ALIGNMENT PIPELINE COMPLETE")
        print("="*60)
        
        stats = pipeline_results['stats']
        print(f"📊 Pipeline Statistics:")
        print(f"   • Input Companies: {stats['input_companies']}")
        print(f"   • Successfully Scraped: {stats['successfully_scraped']}")
        print(f"   • Successfully Analyzed: {stats['analyzed_companies']}")
        print(f"   • Companies Meeting Threshold: {stats['aligned_companies']}")
        print(f"   • Success Rate: {(stats['aligned_companies']/stats['input_companies'])*100:.1f}%")
        
        summary = pipeline_results['summary']
        print(f"\n📈 Results Summary:")
        print(f"   • Average Alignment Score: {summary['average_alignment_score']:.1f}/100")
        print(f"   • Highest Score: {summary['top_score']}/100")
        print(f"   • Highly Aligned (80+): {summary['highly_aligned_count']} companies")
        
        print(f"\n📁 Output Files:")
        for file_type, file_path in pipeline_results['output_files'].items():
            print(f"   • {file_type}: {file_path}")
        
        print("\n✅ Ready for marketing outreach!")
        print("="*60 + "\n")

# Main execution function
async def run_pipeline(input_csv: str = "ycombinator (2).csv", skip_verification: bool = False):
    """Main function to run the complete pipeline"""
    pipeline = GoalsAlignmentPipeline(skip_verification=skip_verification)
    results = await pipeline.run_full_pipeline(input_csv)
    return results

if __name__ == "__main__":
    import sys
    
    # Use command line argument if provided, otherwise default
    input_file = sys.argv[1] if len(sys.argv) > 1 else "ycombinator (2).csv"
    
    asyncio.run(run_pipeline(input_file))