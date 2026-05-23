import requests
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)

class RestClient:
    def __init__(self, base_url: str):
        self.base_url = base_url

    def fetch_data(self, endpoint: str, params: dict = None) -> dict:
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        logger.info(f"Fetching data from {url} with params={params}")
        try:
            response = requests.get(url, params=params)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            logger.error(f"Error fetching data: {e}")
            raise
    def post_data(self, endpoint: str, data: dict = None, json_data: dict = None) -> dict:
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        logger.info(f"Posting data to {url}")
        try:
            if json_data:
                response = requests.post(url, json=json_data)
            else:
                response = requests.post(url, data=data)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            logger.error(f"Error posting data: {e}")
            raise

    def put_data(self, endpoint: str, data: dict = None, json_data: dict = None) -> dict:
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        logger.info(f"Putting data to {url}")
        try:
            if json_data:
                response = requests.put(url, json=json_data)
            else:
                response = requests.put(url, data=data)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            logger.error(f"Error putting data: {e}")
            raise

    def delete_data(self, endpoint: str) -> dict:
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        logger.info(f"Deleting data from {url}")
        try:
            response = requests.delete(url)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            logger.error(f"Error deleting data: {e}")
            raise
