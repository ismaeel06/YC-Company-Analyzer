"""
Y Combinator Company Page Scraper
Extracts detailed company information from YC company pages
"""

import asyncio
import json
import re
from typing import Dict, List, Optional, Any
from urllib.parse import urljoin, urlparse
import yaml
from pathlib import Path

import httpx
from bs4 import BeautifulSoup
from fake_useragent import UserAgent
from asyncio_throttle import Throttler
import logging

class YCCompanyScraper:
    def __init__(self, config_path: str = "config/scraping_config.yaml"):
        self.config = self._load_config(config_path)
        self.client = httpx.AsyncClient(
            timeout=self.config['request_settings']['timeout'],
            follow_redirects=True,
            verify=self.config['request_settings']['verify_ssl']
        )
        self.throttler = Throttler(rate_limit=self.config['rate_limiting']['requests_per_second'])
        self.ua = UserAgent()
        
        # Setup logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """Load scraping configuration"""
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    
    async def scrape_company(self, company_url: str, retries: int = None) -> Optional[Dict[str, Any]]:
        """Scrape a single Y Combinator company page"""
        if retries is None:
            retries = self.config['rate_limiting']['retry_attempts']
            
        try:
            async with self.throttler:
                headers = {'User-Agent': self.ua.random}
                response = await self.client.get(company_url, headers=headers)
                response.raise_for_status()
                
                # Parse the HTML content
                soup = BeautifulSoup(response.text, 'html.parser')
                company_data = self._extract_company_data(soup, company_url)
                
                self.logger.info(f"Successfully scraped: {company_data.get('company_name', 'Unknown')}")
                return company_data
                
        except Exception as e:
            self.logger.error(f"Error scraping {company_url}: {str(e)}")
            if retries > 0:
                await asyncio.sleep(self.config['rate_limiting']['retry_delay'])
                return await self.scrape_company(company_url, retries - 1)
            return None
    
    def _extract_company_data(self, soup: BeautifulSoup, url: str) -> Dict[str, Any]:
        """Extract structured data from YC company page"""
        data = {
            'yc_url': url,
            'scrape_timestamp': asyncio.get_event_loop().time()
        }
        
        # Extract company name from h1 tag
        name_elem = soup.find('h1')
        if name_elem:
            data['company_name'] = name_elem.get_text(strip=True)
        
        # Extract tagline/brief description (appears right after company name)
        # Look for text patterns that indicate tagline
        text_content = soup.get_text()
        lines = [line.strip() for line in text_content.split('\n') if line.strip()]
        
        company_name = data.get('company_name', '')
        if company_name:
            # Find the line with company name and get the next meaningful line
            for i, line in enumerate(lines):
                if company_name in line and i + 1 < len(lines):
                    next_line = lines[i + 1]
                    # Check if next line looks like a description (not navigation/metadata)
                    if (len(next_line) > 20 and 
                        not next_line.startswith('http') and 
                        not any(keyword in next_line.lower() for keyword in ['apply', 'logo', 'batch', 'founded', 'jobs'])):
                        data['tagline'] = next_line
                        break
        
        # Extract COMPLETE detailed description - get full business story
        data['detailed_description'] = self._extract_complete_description(soup, company_name)
        
        # Extract founder information
        data['founders'] = self._extract_founders(soup)
        
        # Extract company details (founded, team size, location)
        data.update(self._extract_company_details(soup))
        
        # Extract website and social links
        data['links'] = self._extract_links(soup)
        
        # Extract YC batch information - look for batch indicators
        batch_text = soup.get_text()
        batch_match = re.search(r'(Fall|Spring|Summer|Winter)\s+(\d{4})', batch_text)
        if batch_match:
            data['yc_batch'] = f"{batch_match.group(1)} {batch_match.group(2)}"
        
        # Extract categories/tags - look for industry links
        categories = []
        links = soup.find_all('a', href=True)
        for link in links:
            href = link.get('href', '')
            if 'industry=' in href or 'companies/industry/' in href:
                category = link.get_text(strip=True)
                if category and len(category) < 50:  # Reasonable category name length
                    categories.append(category)
        
        if categories:
            data['categories'] = list(set(categories))  # Remove duplicates
        
        # Extract location information
        location_patterns = [
            r'San Francisco[,\s]*CA',
            r'New York[,\s]*NY', 
            r'Los Angeles[,\s]*CA',
            r'Boston[,\s]*MA',
            r'Austin[,\s]*TX',
            r'Seattle[,\s]*WA',
            r'Remote',
            r'London[,\s]*England',
            r'Toronto[,\s]*ON'
        ]
        
        text_content = soup.get_text()
        for pattern in location_patterns:
            match = re.search(pattern, text_content, re.IGNORECASE)
            if match:
                data['location'] = match.group(0)
                break
        
        # Clean and validate data
        data = self._clean_data(data)
        
        return data
    
    def _extract_founders(self, soup: BeautifulSoup) -> List[Dict[str, str]]:
        """Extract founder information from modern YC page structure"""
        founders = []
        
        # Look for founder information in the page text
        text_content = soup.get_text()
        
        # Find "Active Founders" section or similar
        lines = [line.strip() for line in text_content.split('\n') if line.strip()]
        
        founder_start_idx = -1
        for i, line in enumerate(lines):
            if 'founder' in line.lower() and ('active' in line.lower() or 'co-founder' in line.lower()):
                founder_start_idx = i
                break
        
        if founder_start_idx >= 0:
            # Look for names and descriptions in the following lines
            for i in range(founder_start_idx + 1, min(founder_start_idx + 10, len(lines))):
                line = lines[i]
                
                # Skip lines that are clearly not founder info
                if any(skip_word in line.lower() for skip_word in ['jobs', 'apply', 'website', 'founded', 'batch']):
                    break
                
                # Look for names (typically proper case words)
                words = line.split()
                potential_name = []
                
                for word in words[:3]:  # First few words are usually names
                    if word[0].isupper() and len(word) > 1:
                        potential_name.append(word)
                    else:
                        break
                
                if len(potential_name) >= 2:  # At least first and last name
                    founder_data = {
                        'name': ' '.join(potential_name),
                        'title': 'Co-founder'
                    }
                    
                    # Try to find description in subsequent lines
                    if i + 1 < len(lines):
                        next_line = lines[i + 1]
                        if len(next_line) > 20 and not next_line.startswith('http'):
                            founder_data['background'] = next_line
                    
                    founders.append(founder_data)
        
    def _extract_complete_description(self, soup: BeautifulSoup, company_name: str) -> str:
        """Extract the complete, detailed business description from YC page"""
        
        # Get all text content and clean it
        all_text = soup.get_text()
        lines = [line.strip() for line in all_text.split('\n') if line.strip()]
        
        # Find the company description section - usually starts after company name and categories
        description_parts = []
        
        # Strategy 1: Look for the main business description block
        # This usually appears after the company name, batch info, and categories
        company_name_found = False
        batch_found = False
        collecting_description = False
        
        i = 0
        while i < len(lines):
            line = lines[i]
            
            # Skip obvious non-content lines
            if (line.startswith('http') or 
                'ycombinator.com' in line or 
                line in ['Apply', 'Jobs', 'Careers', 'Contact', 'About'] or
                len(line) < 10):
                i += 1
                continue
            
            # Look for company name occurrence
            if company_name and company_name.lower() in line.lower():
                company_name_found = True
                i += 1
                continue
            
            # Look for batch information (Spring/Summer/Fall/Winter + year)
            if re.search(r'(Spring|Summer|Fall|Winter)\s+20\d{2}', line):
                batch_found = True
                i += 1
                continue
            
            # Start collecting after we've seen company info
            if company_name_found and not collecting_description:
                # Look for the start of business description
                if (len(line) > 30 and 
                    any(indicator in line.lower() for indicator in [
                        'we build', 'we help', 'we are', 'we\'re building', 'we create',
                        'is a', 'is an', 'provides', 'offers', 'platform', 'solution',
                        '%', '$', 'industry', 'companies', 'customers', 'users'
                    ]) and
                    not any(skip in line.lower() for skip in [
                        'founder', 'ceo', 'apply', 'job', 'career', 'contact', 'twitter', 'linkedin'
                    ])):
                    collecting_description = True
                    description_parts.append(line)
                    i += 1
                    continue
            
            # Continue collecting description lines
            if collecting_description:
                # Stop if we hit founder section or other sections
                if any(stop_word in line.lower() for stop_words in [
                    ['founder', 'ceo', 'co-founder'],
                    ['job', 'jobs', 'career', 'careers'], 
                    ['contact', 'apply'],
                    ['twitter', 'linkedin', 'facebook'],
                    ['batch:', 'founded:', 'team size:'],
                    ['home', 'companies', 'about']
                ] for stop_word in stop_words):
                    # But check if this might be a founder background in the description
                    if ('founder' in line.lower() and len(description_parts) > 0 and
                        any(keyword in line.lower() for keyword in ['worked', 'experience', 'background', 'previously', 'ex-'])):
                        description_parts.append(line)
                        i += 1
                        continue
                    else:
                        break
                
                # Add lines that are part of the business description
                if (len(line) > 15 and 
                    not line.startswith('http') and
                    not all(char.isupper() for char in line.replace(' ', '')) and  # Skip all-caps titles
                    not re.match(r'^\d+\.$', line)):  # Skip numbered lists without content
                    description_parts.append(line)
                
                # Look ahead to see if we should continue
                if i + 1 < len(lines):
                    next_line = lines[i + 1]
                    # If next line looks like it continues the story, keep going
                    if (len(next_line) > 20 and 
                        not any(stop in next_line.lower() for stop in ['job', 'apply', 'contact', 'twitter'])):
                        i += 1
                        continue
            
            i += 1
        
        # Strategy 2: If we didn't get enough content, look for paragraph-style descriptions
        if len(' '.join(description_parts)) < 100:
            description_parts = []
            
            # Look for longer coherent text blocks
            text_blocks = re.split(r'\n\s*\n', all_text)
            for block in text_blocks:
                block = block.strip()
                if (len(block) > 100 and 
                    any(keyword in block.lower() for keyword in [
                        'we build', 'we help', 'platform', 'solution', 'industry', 
                        'customers', 'companies', '$', '%', 'market'
                    ]) and
                    not any(skip in block.lower() for skip in [
                        'y combinator', 'apply now', 'jobs at', 'founded:', 'batch:'
                    ])):
                    # Clean up the block
                    sentences = re.split(r'[.!?]+', block)
                    meaningful_sentences = []
                    
                    for sentence in sentences:
                        sentence = sentence.strip()
                        if (len(sentence) > 20 and 
                            not sentence.startswith('http') and
                            not any(skip in sentence.lower() for skip in ['apply', 'job', 'career'])):
                            meaningful_sentences.append(sentence)
                    
                    if meaningful_sentences:
                        description_parts.extend(meaningful_sentences)
                        break
        
        # Strategy 3: Fallback - extract key business sentences
        if len(' '.join(description_parts)) < 50:
            description_parts = []
            
            # Split all text into sentences and find business-relevant ones
            all_sentences = re.split(r'[.!?]+', all_text)
            
            for sentence in all_sentences:
                sentence = sentence.strip()
                if (len(sentence) > 30 and
                    any(keyword in sentence.lower() for keyword in [
                        'we build', 'we help', 'we are building', 'we create',
                        'platform for', 'solution for', 'tool for',
                        'automate', 'optimize', 'streamline', 'efficiency',
                        'ai for', 'software for', 'app for'
                    ]) and
                    not any(skip in sentence.lower() for skip in [
                        'y combinator', 'apply', 'job', 'founder', 'ceo'
                    ])):
                    description_parts.append(sentence)
                    
                    # Get next few related sentences
                    sentence_idx = all_sentences.index(sentence)
                    for next_idx in range(sentence_idx + 1, min(sentence_idx + 4, len(all_sentences))):
                        next_sentence = all_sentences[next_idx].strip()
                        if (len(next_sentence) > 20 and
                            not any(skip in next_sentence.lower() for skip in [
                                'apply', 'job', 'founder', 'twitter', 'linkedin'
                            ])):
                            description_parts.append(next_sentence)
                        else:
                            break
                    break
        
        # Clean and join the description parts
        if description_parts:
            # Remove duplicates while preserving order
            unique_parts = []
            for part in description_parts:
                if part not in unique_parts and len(part.strip()) > 10:
                    unique_parts.append(part.strip())
            
            # Join with proper punctuation
            full_description = []
            for part in unique_parts:
                # Add period if not already punctuated
                if not part.endswith(('.', '!', '?', ':')):
                    part += '.'
                full_description.append(part)
            
            result = ' '.join(full_description)
            
            # Clean up spacing and formatting
            result = re.sub(r'\s+', ' ', result)  # Multiple spaces to single
            result = re.sub(r'\s*\.\s*\.', '.', result)  # Remove double periods
            result = result.strip()
            
            return result
        
        return ""
    
    def _extract_company_details(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """Extract company details like location, team size, founded year"""
        details = {}
        
        # Look for detail sections
        detail_divs = soup.find_all('div', class_=re.compile('.*detail.*|.*info.*', re.I))
        
        for div in detail_divs:
            text = div.get_text().lower()
            
            # Extract location
            if 'location' in text or any(city in text for city in ['san francisco', 'new york', 'london']):
                details['location'] = div.get_text(strip=True)
            
            # Extract team size
            if 'team' in text or 'employee' in text:
                numbers = re.findall(r'\d+', div.get_text())
                if numbers:
                    details['team_size'] = int(numbers[0])
            
            # Extract founded year
            if 'founded' in text or 'started' in text:
                years = re.findall(r'20\d{2}', div.get_text())
                if years:
                    details['founded_year'] = int(years[0])
        
        return details
    
    def _extract_links(self, soup: BeautifulSoup) -> Dict[str, str]:
        """Extract website and social media links"""
        links = {}
        
        # First, look for the company website in the page text using regex
        text_content = soup.get_text()
        # Look for URLs that are likely company websites (not YC/social media)
        website_patterns = [
            r'https?://[a-zA-Z0-9.-]+\.(?:com|ai|io|co|net|org)/?(?:\s|$)',
            r'[a-zA-Z0-9.-]+\.(?:com|ai|io|co)(?:\s|/|$)'
        ]
        
        for pattern in website_patterns:
            matches = re.findall(pattern, text_content)
            for match in matches:
                url = match.strip().rstrip('/')
                # Skip YC and common social media domains
                if not any(domain in url.lower() for domain in [
                    'ycombinator.com', 'linkedin.com', 'twitter.com', 'x.com', 
                    'github.com', 'facebook.com', 'startupschool.org', 'bookface-images'
                ]):
                    if not url.startswith('http'):
                        url = 'https://' + url
                    links['website'] = url.rstrip('/')
                    break
            if 'website' in links:
                break
        
        # Then look for social media links in HTML links
        link_elems = soup.find_all('a', href=True)
        
        for link in link_elems:
            href = link['href']
            
            # Skip YC internal links
            if 'ycombinator.com' in href or 'startupschool.org' in href:
                continue
            
            # Classify external links
            if any(domain in href for domain in ['linkedin.com/in/', 'linkedin.com/company/']):
                if 'linkedin' not in links:  # Don't override if already found
                    links['linkedin'] = href
            elif 'twitter.com' in href or 'x.com' in href:
                if 'twitter' not in links:
                    links['twitter'] = href
            elif 'github.com' in href:
                if 'github' not in links:
                    links['github'] = href
        
        return links
    
    def _clean_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Clean and validate extracted data"""
        # Remove empty strings and None values
        cleaned = {}
        for key, value in data.items():
            if value is not None and value != "":
                if isinstance(value, str):
                    # Clean whitespace
                    value = re.sub(r'\s+', ' ', value).strip()
                    if len(value) > 0:
                        cleaned[key] = value
                else:
                    cleaned[key] = value
        
        # Ensure minimum required fields
        if 'company_name' not in cleaned:
            cleaned['company_name'] = 'Unknown Company'
        
        if 'detailed_description' not in cleaned and 'tagline' in cleaned:
            cleaned['detailed_description'] = cleaned['tagline']
        
        return cleaned
    
    async def scrape_multiple_companies(self, company_urls: List[str]) -> List[Dict[str, Any]]:
        """Scrape multiple companies concurrently"""
        self.logger.info(f"Starting to scrape {len(company_urls)} companies...")
        
        # Create semaphore to limit concurrent requests
        semaphore = asyncio.Semaphore(5)  # Max 5 concurrent requests
        
        async def scrape_with_semaphore(url):
            async with semaphore:
                return await self.scrape_company(url)
        
        # Execute scraping tasks
        tasks = [scrape_with_semaphore(url) for url in company_urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out None results and exceptions
        successful_results = []
        for result in results:
            if isinstance(result, dict):
                successful_results.append(result)
            elif isinstance(result, Exception):
                self.logger.error(f"Scraping task failed: {result}")
        
        self.logger.info(f"Successfully scraped {len(successful_results)} out of {len(company_urls)} companies")
        return successful_results
    
    async def close(self):
        """Close the HTTP client"""
        await self.client.aclose()

# Utility function for easy usage
async def scrape_yc_companies(urls: List[str]) -> List[Dict[str, Any]]:
    """Convenience function to scrape YC companies"""
    scraper = YCCompanyScraper()
    try:
        results = await scraper.scrape_multiple_companies(urls)
        return results
    finally:
        await scraper.close()

if __name__ == "__main__":
    # Test with a few URLs
    test_urls = [
        "https://www.ycombinator.com/companies/everest",
        "https://www.ycombinator.com/companies/luminal"
    ]
    
    async def test_scraper():
        results = await scrape_yc_companies(test_urls)
        for result in results:
            print(json.dumps(result, indent=2))
    
    asyncio.run(test_scraper())