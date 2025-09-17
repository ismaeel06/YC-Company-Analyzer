"""
Goals Alignment Validator - Main Entry Point
============================================

A streamlined AI-powered system to analyze Y Combinator companies for business alignment.

Usage:
  python main.py --mode complete          # Full pipeline with LLM analysis
  python main.py --mode scrape-only       # Only scrape and save data to CSV
  python main.py --mode test              # Test on 10 random companies
  python main.py --config-check           # Verify configuration
"""

import asyncio
import sys
import argparse
import json
import pandas as pd
import random
from pathlib import Path
from datetime import datetime

# Add project root to path
sys.path.append(str(Path(__file__).parent))

from pipeline.orchestrator import GoalsAlignmentPipeline

def main():
    parser = argparse.ArgumentParser(
        description='Goals Alignment Validator - AI-powered startup analysis',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --mode complete                    # Full analysis pipeline
  python main.py --mode scrape-only --input data.csv  # Only scrape data
  python main.py --mode test                        # Test on 10 random companies
  python main.py --config-check                     # Check configuration
        """
    )
    
    parser.add_argument('--mode', choices=['complete', 'scrape-only', 'test'],
                       default='complete',
                       help='Operation mode (default: complete)')
    parser.add_argument('--input', '-i', 
                       default='ycombinator (2).csv',
                       help='Input CSV file with company data (default: ycombinator (2).csv)')
    parser.add_argument('--config-check', action='store_true',
                       help='Check configuration files and exit')
    
    args = parser.parse_args()
    
    # Configuration check
    if args.config_check:
        check_configuration()
        return
    
    # Run the appropriate mode
    print("🎯 GOALS ALIGNMENT VALIDATOR")
    print("=" * 50)
    
    if args.mode == 'complete':
        run_complete_mode(args.input)
    elif args.mode == 'scrape-only':
        run_scrape_only_mode(args.input)
    elif args.mode == 'test':
        run_test_mode()

def run_complete_mode(input_file: str):
    """Run the complete pipeline with full LLM analysis"""
    print("🚀 COMPLETE MODE - Full Pipeline Analysis")
    print("=" * 50)
    print(f"📄 Input file: {input_file}")
    print("🧠 LLM analysis: ENABLED")
    print("🔍 Manual verification: ENABLED")
    
    asyncio.run(_run_pipeline_mode(input_file, skip_verification=False))

def run_scrape_only_mode(input_file: str):
    """Run only data scraping and save to both CSV and JSON"""
    print("🕷️  SCRAPE-ONLY MODE - Data Collection")
    print("=" * 50)
    print(f"📄 Input file: {input_file}")
    print("🧠 LLM analysis: DISABLED")
    print("💾 Output: Both CSV and JSON with scraped company data")
    
    asyncio.run(_run_scrape_only_pipeline(input_file))

def run_test_mode():
    """Run test mode on 10 random companies - scrapes fresh data"""
    print("🧪 TEST MODE - 10 Random Companies")
    print("=" * 50)
    print("📄 Input file: ycombinator (2).csv")
    print("🕷️ Will scrape 10 random companies fresh")
    print("🧠 LLM analysis: ENABLED")
    print("🔍 Manual verification: DISABLED (automated for testing)")
    
    try:
        # Create random sample from original CSV
        temp_csv = create_random_sample_from_original("ycombinator (2).csv", sample_size=10)
        
        # Run the pipeline with the temporary CSV
        asyncio.run(_run_pipeline_mode(temp_csv, skip_verification=True))
        
        # Clean up temporary CSV
        Path(temp_csv).unlink()
        print(f"🗑️  Cleaned up temporary file: {temp_csv}")
        
    except Exception as e:
        print(f"❌ Test mode failed: {e}")

async def _run_pipeline_mode(input_file: str, skip_verification: bool = False):
    """Run the full pipeline"""
    pipeline = GoalsAlignmentPipeline(skip_verification=skip_verification)
    results = await pipeline.run_full_pipeline(input_file)
    return results

async def _run_scrape_only_pipeline(input_file: str):
    """Run only the scraping part of the pipeline"""
    pipeline = GoalsAlignmentPipeline(skip_verification=True)
    
    try:
        print("📄 Loading input CSV...")
        company_urls = pipeline._load_input_csv(input_file)
        print(f"✅ Loaded {len(company_urls)} company URLs")
        
        print("🕷️ Scraping company data...")
        scraped_data = await pipeline.scraper.scrape_multiple_companies(company_urls)
        print(f"✅ Successfully scraped {len(scraped_data)} companies")
        
        # Save scraped data as JSON (for potential future use)
        json_file = pipeline.data_dir / f"scraped_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(json_file, 'w') as f:
            json.dump(scraped_data, f, indent=2)
        print(f"💾 Saved JSON data: {json_file}")
        
        # Create comprehensive CSV for business use
        csv_file = pipeline.data_dir / f"company_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        create_business_ready_csv(scraped_data, csv_file)
        print(f"📊 Created business CSV: {csv_file}")
        
        # Print summary
        print("\n" + "=" * 50)
        print("✅ SCRAPING COMPLETE")
        print(f"📊 Total companies processed: {len(scraped_data)}")
        print(f"📁 JSON data file: {json_file}")
        print(f"📁 Business-ready CSV: {csv_file}")
        print("💡 Both formats saved - use JSON for technical analysis, CSV for business review")
        print("=" * 50)
        
    except Exception as e:
        print(f"❌ Scraping failed: {e}")
        raise
    finally:
        await pipeline.scraper.close()

def create_business_ready_csv(scraped_data: list, output_file: Path):
    """Create a business-friendly CSV with all scraped company data"""
    csv_data = []
    for data in scraped_data:
        founders_info = []
        for founder in data.get('founders', []):
            name = founder.get('name', 'Unknown')
            title = founder.get('title', '')
            background = founder.get('background', '')
            founder_info = f"{name} ({title})" if title else name
            if background:
                founder_info += f": {background}"
            founders_info.append(founder_info)
        
        row = {
            'company_name': data.get('company_name', ''),
            'yc_url': data.get('yc_url', ''),
            'website': data.get('links', {}).get('website', ''),
            'yc_batch': data.get('yc_batch', ''),
            'location': data.get('location', ''),
            'categories': ', '.join(data.get('categories', [])),
            'short_description': data.get('short_description', ''),
            'detailed_description': data.get('detailed_description', ''),
            'description_quality': 'Good' if len(data.get('detailed_description', '')) > 100 else 'Limited',
            'founders': ' | '.join(founders_info),
            'linkedin': data.get('links', {}).get('linkedin', ''),
            'twitter': data.get('links', {}).get('twitter', ''),
            'github': data.get('links', {}).get('github', ''),
            'scrape_timestamp': data.get('scrape_timestamp', ''),
        }
        csv_data.append(row)
    
    # Sort by company name
    csv_data.sort(key=lambda x: x['company_name'])
    
    df = pd.DataFrame(csv_data)
    df.to_csv(output_file, index=False)

def create_random_sample_from_original(input_file: str, sample_size: int = 10) -> str:
    """Create a CSV with random sample of companies from original CSV"""
    
    print(f"📂 Loading data from {input_file}")
    
    try:
        df = pd.read_csv(input_file)
        print(f"📊 Found {len(df)} companies in CSV")
        
        # Filter companies with valid URLs
        valid_companies = df[df['!py-4 href'].notna() & (df['!py-4 href'] != '')].copy()
        print(f"✅ {len(valid_companies)} companies have valid URLs")
        
        # Sample random companies
        if len(valid_companies) < sample_size:
            print(f"⚠️  Only {len(valid_companies)} valid companies available, using all")
            sample_companies = valid_companies
        else:
            sample_companies = valid_companies.sample(n=sample_size, random_state=None)
        
        print(f"🎯 Selected {len(sample_companies)} companies for testing:")
        for i, (_, company) in enumerate(sample_companies.iterrows(), 1):
            # Use the correct column names from the CSV
            company_name = company.get('_coName_i9oky_470', 'Unknown')
            batch = company.get('pill', 'Unknown batch')
            print(f"   {i}. {company_name} ({batch})")
        
        # Save to temporary CSV
        temp_csv = f"temp_test_sample_{len(sample_companies)}.csv"
        sample_companies.to_csv(temp_csv, index=False)
        
        print(f"💾 Created temporary CSV: {temp_csv}")
        return temp_csv
        
    except Exception as e:
        print(f"❌ Error creating random sample: {e}")
        raise

def create_random_sample_csv(json_file: str, sample_size: int = 10) -> str:
    """Create a CSV with random sample of companies from JSON data"""
    
    print(f"📂 Loading data from {json_file}")
    
    with open(json_file, 'r') as f:
        companies = json.load(f)
    
    print(f"📊 Found {len(companies)} companies in JSON")
    
    # Filter companies with good descriptions
    valid_companies = [
        company for company in companies 
        if company.get('detailed_description') and 
           len(company.get('detailed_description', '')) > 50 and
           company.get('yc_url')
    ]
    
    print(f"✅ {len(valid_companies)} companies have good descriptions")
    
    # Sample random companies
    if len(valid_companies) < sample_size:
        print(f"⚠️  Only {len(valid_companies)} valid companies available, using all")
        sample_companies = valid_companies
    else:
        sample_companies = random.sample(valid_companies, sample_size)
    
    print(f"🎯 Selected {len(sample_companies)} companies for testing:")
    for i, company in enumerate(sample_companies, 1):
        print(f"   {i}. {company.get('company_name', 'Unknown')} ({company.get('yc_batch', 'Unknown batch')})")
    
    # Create CSV data compatible with pipeline
    csv_data = []
    for company in sample_companies:
        row = {
            '!py-4 href': company.get('yc_url', ''),  # Column name expected by pipeline
            'company_name': company.get('company_name', ''),
            'batch': company.get('yc_batch', ''),
        }
        csv_data.append(row)
    
    # Save to temporary CSV
    df = pd.DataFrame(csv_data)
    temp_csv = f"temp_test_sample_{len(sample_companies)}.csv"
    df.to_csv(temp_csv, index=False)
    
    print(f"💾 Created temporary CSV: {temp_csv}")
    return temp_csv

def check_configuration():
    """Check if all configuration files are properly set up"""
    print("🔍 Checking configuration...")
    
    config_files = [
        'config/company_goals.yaml',
        'config/filtering_criteria.yaml', 
        'config/scraping_config.yaml',
        'config/api_keys.env'
    ]
    
    missing_files = []
    for config_file in config_files:
        if not Path(config_file).exists():
            missing_files.append(config_file)
    
    if missing_files:
        print("❌ Missing configuration files:")
        for file in missing_files:
            print(f"   • {file}")
        print("\n💡 Please create the missing files based on .example templates")
        return False
    
    # Check API key
    try:
        from dotenv import load_dotenv
        import os
        load_dotenv('config/api_keys.env')
        
        if not os.getenv('OPENAI_API_KEY'):
            print("❌ OPENAI_API_KEY not found in config/api_keys.env")
            print("💡 Please add your OpenAI API key to config/api_keys.env")
            return False
    except Exception as e:
        print(f"❌ Error checking API key: {e}")
        return False
    
    print("✅ Configuration looks good!")
    return True

if __name__ == "__main__":
    main()