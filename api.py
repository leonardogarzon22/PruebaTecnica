import requests
import logging
import urllib.request  
import json            
from typing import Dict, Any
import urllib3


urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger()
logger.setLevel(logging.INFO)

TIMEOUT = 10 

def fetch_country(country_code: str) -> Dict[str, Any]:

    url = f"https://restcountries.com/v3.1/alpha/{country_code}?fields=name,capital,region,currencies,latlng"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as response:
            data = json.loads(response.read().decode())
            
            if isinstance(data, list):
                return data[0] if data else {}
            return data
            
    except Exception as e:
        logger.error(f"Error al consultar REST Countries con urllib ({country_code}): {e}")
        return {"error": str(e)}
    
def fetch_weather(lat: float, lon: float, start_date: str, end_date: str) -> Dict[str, Any]:
    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start_date,
        "end_date": end_date,
        "daily": ["temperature_2m_max", "temperature_2m_min", "precipitation_sum"],
        "timezone": "auto"
    }
    try:
        response = requests.get(url, params=params, timeout=TIMEOUT)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logger.error(f"Error al consultar Open-Meteo en coords ({lat}, {lon}): {e}")
        return {"error": str(e)}

def fetch_holidays(year: str, country_code: str) -> Dict[str, Any]:
    url = f"https://date.nager.at/api/v3/PublicHolidays/{year}/{country_code}"
    try:
        response = requests.get(url, timeout=TIMEOUT, verify=False)
        if response.status_code == 404:
            return {"holidays": []} 
        response.raise_for_status()
        return {"holidays": response.json()}
    except Exception as e:
        logger.error(f"Error al consultar Nager.Date ({country_code} - año {year}): {e}")
        return {"error": str(e)}