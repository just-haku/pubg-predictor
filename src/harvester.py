import os
import io
import gzip
import json
import logging
import requests
from typing import List, Dict, Any, Optional
from dotenv import load_dotenv

# Set up logging configuration
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("PUBGTelemetryHarvester")


class PUBGTelemetryHarvester:
    """
    A class to interact with the PUBG API, harvest match IDs, retrieve telemetry URLs,
    and download/decompress telemetry event streams.
    """
    
    BASE_URL = "https://api.pubg.com/shards"
    
    def __init__(self, api_key: Optional[str] = None, shard: str = "steam"):
        """
        Initializes the harvester, loading the API key from environment if not provided.
        
        Args:
            api_key: Optional PUBG Developer API key. If not provided, loads from .env file.
            shard: The platform shard (default is 'steam').
        """
        # Load environment variables from .env file
        load_dotenv()
        
        self.api_key = api_key or os.getenv("PUBG_API_KEY")
        self.shard = shard
        
        if not self.api_key or self.api_key == "YOUR_ACTUAL_API_KEY_HERE":
            logger.warning("No valid PUBG_API_KEY found. API requests will fail unless a valid key is set.")
        
        self.headers = {
            "Authorization": f"Bearer {self.api_key}" if self.api_key else "",
            "Accept": "application/vnd.api+json"
        }
        logger.info(f"Initialized PUBGTelemetryHarvester for shard '{self.shard}'")

    def fetch_sample_match_ids(self) -> List[str]:
        """
        Queries the PUBG API samples endpoint to retrieve a list of recent match IDs.
        
        Returns:
            A list of match ID strings.
        """
        url = f"{self.BASE_URL}/{self.shard}/samples"
        logger.info(f"Fetching sample matches from: {url}")
        
        try:
            response = requests.get(url, headers=self.headers, timeout=15)
            response.raise_for_status()
            
            payload = response.json()
            matches_data = payload.get("data", {}).get("relationships", {}).get("matches", {}).get("data", [])
            match_ids = [m["id"] for m in matches_data if "id" in m]
            
            logger.info(f"Successfully retrieved {len(match_ids)} sample match IDs.")
            return match_ids
            
        except requests.exceptions.HTTPError as http_err:
            logger.error(f"HTTP error occurred while fetching sample matches: {http_err}")
            if response.status_code == 401:
                logger.error("Unauthorized: Please check if your PUBG_API_KEY is correct.")
        except Exception as err:
            logger.error(f"An error occurred while fetching sample matches: {err}")
            
        return []

    def get_telemetry_url(self, match_id: str) -> Optional[str]:
        """
        Queries detail for a specific match to extract its telemetry asset URL.
        
        Args:
            match_id: The UUID of the match.
            
        Returns:
            The AWS S3/CDN URL string of the telemetry data, or None if not found.
        """
        url = f"{self.BASE_URL}/{self.shard}/matches/{match_id}"
        logger.info(f"Querying match details for ID: {match_id}")
        
        try:
            response = requests.get(url, headers=self.headers, timeout=15)
            response.raise_for_status()
            
            payload = response.json()
            included = payload.get("included", [])
            
            for item in included:
                if item.get("type") == "asset" and item.get("attributes", {}).get("name") == "telemetry":
                    telemetry_url = item.get("attributes", {}).get("URL")
                    if telemetry_url:
                        logger.info(f"Isolated telemetry URL for match {match_id}: {telemetry_url}")
                        return telemetry_url
            
            logger.warning(f"No telemetry asset found in match {match_id}")
            
        except requests.exceptions.HTTPError as http_err:
            logger.error(f"HTTP error occurred while retrieving match {match_id}: {http_err}")
        except Exception as err:
            logger.error(f"An error occurred while retrieving match {match_id}: {err}")
            
        return None

    def download_telemetry(self, telemetry_url: str) -> List[Dict[str, Any]]:
        """
        Streams and decompresses a telemetry JSON.GZ payload directly into memory.
        
        Args:
            telemetry_url: The AWS S3/CDN URL for the telemetry asset.
            
        Returns:
            A list of dictionary objects representing the raw telemetry events.
        """
        logger.info(f"Downloading telemetry from: {telemetry_url}")
        
        try:
            # S3/CDN telemetry URLs do not require authorization headers
            response = requests.get(telemetry_url, stream=True, timeout=30)
            response.raise_for_status()
            
            # Read content into memory and decompress gzip
            compressed_data = io.BytesIO(response.content)
            with gzip.GzipFile(fileobj=compressed_data) as decompressed_file:
                telemetry_events = json.load(decompressed_file)
                
            logger.info(f"Successfully decompressed {len(telemetry_events)} telemetry events into memory.")
            return telemetry_events
            
        except requests.exceptions.HTTPError as http_err:
            logger.error(f"HTTP error occurred while downloading telemetry: {http_err}")
        except gzip.BadGzipFile:
            logger.error("Failed to decompress telemetry payload: Not a valid gzip file.")
        except json.JSONDecodeError:
            logger.error("Failed to parse telemetry payload: Invalid JSON structure.")
        except Exception as err:
            logger.error(f"An error occurred while fetching telemetry: {err}")
            
        return []
