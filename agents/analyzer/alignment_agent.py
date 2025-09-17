"""
AI-Powered Goals Alignment Agent
Analyzes company data against business goals and vision using OpenAI
"""

import json
import yaml
from typing import Dict, List, Any, Optional
from pathlib import Path
import logging
from dataclasses import dataclass

import openai
from openai import OpenAI
from dotenv import load_dotenv
import os

@dataclass
class AlignmentResult:
    """Structure for alignment analysis results"""
    company_name: str
    alignment_score: int  # 0-100
    vision_alignment: int
    product_relevance: int  
    market_overlap: int
    partnership_potential: int
    reasoning: str
    key_strengths: List[str]
    concerns: List[str]
    recommendation: str

class GoalsAlignmentAgent:
    def __init__(self, 
                 goals_config_path: str = "config/company_goals.yaml",
                 filtering_config_path: str = "config/filtering_criteria.yaml",
                 api_keys_path: str = "config/api_keys.env"):
        
        # Load environment variables
        load_dotenv(api_keys_path)
        
        # Initialize OpenAI client
        self.client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))
        
        # Load configurations
        self.goals_config = self._load_config(goals_config_path)
        self.filtering_config = self._load_config(filtering_config_path)
        
        # Setup logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """Load YAML configuration file"""
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    
    def analyze_company_alignment(self, company_data: Dict[str, Any]) -> AlignmentResult:
        """Analyze a single company's alignment with our goals"""
        
        try:
            # Create the analysis prompt
            prompt = self._create_analysis_prompt(company_data)
            
            # Get AI analysis
            response = self.client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system", "content": self._get_system_prompt()},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=1500
            )
            
            # Parse the response
            analysis = self._parse_ai_response(response.choices[0].message.content, company_data)
            
            self.logger.info(f"Analyzed {company_data.get('company_name', 'Unknown')} - Score: {analysis.alignment_score}")
            return analysis
            
        except Exception as e:
            self.logger.error(f"Error analyzing {company_data.get('company_name', 'Unknown')}: {str(e)}")
            return self._create_fallback_result(company_data)
    
    def _get_system_prompt(self) -> str:
        """Create the system prompt for AI analysis"""
        return f"""You are an expert business analyst specializing in identifying strategic partnerships and market alignment opportunities.

Your role is to analyze startup companies and evaluate their alignment with our business goals:

COMPANY VISION: {self.goals_config['company_vision']}
COMPANY MISSION: {self.goals_config['company_mission']}

TARGET DOMAINS: {', '.join(self.goals_config['target_domains'])}
TARGET INDUSTRIES: {', '.join(self.goals_config['target_industries'])}

POSITIVE INDICATORS: {', '.join(self.goals_config['positive_keywords'])}
AVOID CATEGORIES: {', '.join(self.goals_config['avoid_categories'])}

Scoring Criteria (0-100 each):
1. Vision Alignment: How well does their vision align with ours?
2. Product Relevance: Is their product/service relevant to business automation?
3. Market Overlap: Do they serve similar target markets?
4. Partnership Potential: Could we collaborate or integrate?

Provide your analysis in the following JSON format:
{{
    "vision_alignment": {{score 0-100}},
    "product_relevance": {{score 0-100}},
    "market_overlap": {{score 0-100}}, 
    "partnership_potential": {{score 0-100}},
    "reasoning": "{{detailed explanation}}",
    "key_strengths": ["{{strength 1}}", "{{strength 2}}", ...],
    "concerns": ["{{concern 1}}", "{{concern 2}}", ...],
    "recommendation": "{{HIGHLY_ALIGNED|MODERATELY_ALIGNED|POORLY_ALIGNED}}"
}}

Be thorough but concise. Focus on business automation, AI solutions, and process optimization potential."""

    def _create_analysis_prompt(self, company_data: Dict[str, Any]) -> str:
        """Create the user prompt with company data"""
        company_name = company_data.get('company_name', 'Unknown Company')
        description = company_data.get('detailed_description', company_data.get('tagline', 'No description available'))
        categories = company_data.get('categories', [])
        yc_batch = company_data.get('yc_batch', 'Unknown')
        founders = company_data.get('founders', [])
        links = company_data.get('links', {})
        
        prompt = f"""Please analyze this Y Combinator company for alignment with our business goals:

COMPANY: {company_name}
YC BATCH: {yc_batch}
CATEGORIES: {', '.join(categories) if categories else 'Not specified'}

DESCRIPTION:
{description}

"""
        
        # Add founder information if available
        if founders:
            prompt += "FOUNDERS:\n"
            for founder in founders:
                name = founder.get('name', 'Unknown')
                title = founder.get('title', '')
                background = founder.get('background', '')
                prompt += f"- {name} ({title}): {background}\n"
            prompt += "\n"
        
        # Add website if available
        if links.get('website'):
            prompt += f"WEBSITE: {links['website']}\n\n"
        
        prompt += """Based on this information, analyze their alignment with our business automation and AI solutions focus. 
Consider potential for partnership, market synergies, and complementary offerings.

Provide your analysis in the specified JSON format."""
        
        return prompt
    
    def _parse_ai_response(self, response_text: str, company_data: Dict[str, Any]) -> AlignmentResult:
        """Parse AI response and create AlignmentResult"""
        try:
            # Extract JSON from response
            json_start = response_text.find('{')
            json_end = response_text.rfind('}') + 1
            
            if json_start >= 0 and json_end > json_start:
                json_str = response_text[json_start:json_end]
                analysis_data = json.loads(json_str)
            else:
                raise ValueError("No valid JSON found in response")
            
            # Calculate weighted overall score
            weights = self.filtering_config['scoring_weights']
            overall_score = (
                analysis_data['vision_alignment'] * weights['vision_alignment'] +
                analysis_data['product_relevance'] * weights['product_relevance'] +
                analysis_data['market_overlap'] * weights['market_overlap'] +
                analysis_data['partnership_potential'] * weights['partnership_potential']
            )
            
            return AlignmentResult(
                company_name=company_data.get('company_name', 'Unknown'),
                alignment_score=int(overall_score),
                vision_alignment=analysis_data['vision_alignment'],
                product_relevance=analysis_data['product_relevance'],
                market_overlap=analysis_data['market_overlap'],
                partnership_potential=analysis_data['partnership_potential'],
                reasoning=analysis_data['reasoning'],
                key_strengths=analysis_data.get('key_strengths', []),
                concerns=analysis_data.get('concerns', []),
                recommendation=analysis_data.get('recommendation', 'UNKNOWN')
            )
            
        except Exception as e:
            self.logger.error(f"Error parsing AI response: {str(e)}")
            return self._create_fallback_result(company_data)
    
    def _create_fallback_result(self, company_data: Dict[str, Any]) -> AlignmentResult:
        """Create a basic result when AI analysis fails"""
        return AlignmentResult(
            company_name=company_data.get('company_name', 'Unknown'),
            alignment_score=0,
            vision_alignment=0,
            product_relevance=0,
            market_overlap=0,
            partnership_potential=0,
            reasoning="Analysis failed - could not evaluate alignment",
            key_strengths=[],
            concerns=["Analysis error occurred"],
            recommendation="ANALYSIS_FAILED"
        )
    
    async def analyze_multiple_companies(self, companies_data: List[Dict[str, Any]]) -> List[AlignmentResult]:
        """Analyze multiple companies"""
        self.logger.info(f"Starting alignment analysis for {len(companies_data)} companies...")
        
        results = []
        for i, company_data in enumerate(companies_data, 1):
            self.logger.info(f"Analyzing company {i}/{len(companies_data)}: {company_data.get('company_name', 'Unknown')}")
            
            result = self.analyze_company_alignment(company_data)
            results.append(result)
            
            # Add small delay to respect API rate limits
            if i % 10 == 0:
                import asyncio
                await asyncio.sleep(1)
        
        self.logger.info(f"Completed analysis for {len(results)} companies")
        return results
    
    def filter_aligned_companies(self, analysis_results: List[AlignmentResult]) -> List[AlignmentResult]:
        """Filter companies that meet alignment criteria"""
        min_score = self.filtering_config['min_alignment_score']
        
        aligned_companies = [
            result for result in analysis_results 
            if result.alignment_score >= min_score and result.recommendation != 'ANALYSIS_FAILED'
        ]
        
        # Sort by alignment score if configured
        if self.filtering_config['output_settings']['sort_by_score']:
            aligned_companies.sort(key=lambda x: x.alignment_score, reverse=True)
        
        # Limit results if configured
        max_companies = self.filtering_config['output_settings']['max_companies']
        if max_companies and len(aligned_companies) > max_companies:
            aligned_companies = aligned_companies[:max_companies]
        
        self.logger.info(f"Filtered to {len(aligned_companies)} aligned companies (min score: {min_score})")
        return aligned_companies

# Utility function for easy usage
async def analyze_companies_alignment(companies_data: List[Dict[str, Any]]) -> List[AlignmentResult]:
    """Convenience function to analyze company alignment"""
    agent = GoalsAlignmentAgent()
    results = await agent.analyze_multiple_companies(companies_data)
    return agent.filter_aligned_companies(results)

if __name__ == "__main__":
    # Test with sample company data
    test_data = [
        {
            "company_name": "Test AI Automation Co",
            "detailed_description": "We build AI agents that automate business workflows and reduce manual processes for enterprises",
            "categories": ["B2B", "Enterprise"],
            "yc_batch": "Summer 2025"
        }
    ]
    
    import asyncio
    
    async def test_analysis():
        results = await analyze_companies_alignment(test_data)
        for result in results:
            print(f"Company: {result.company_name}")
            print(f"Score: {result.alignment_score}")
            print(f"Reasoning: {result.reasoning}")
            print("-" * 50)
    
    asyncio.run(test_analysis())