from typing import Dict, Any, List

def format_country_data(
    job_id: str, 
    country_code: str, 
    date_range: Dict[str, str],
    country: Dict[str, Any], 
    weather: Dict[str, Any], 
    holidays: Dict[str, Any]
) -> Dict[str, Any]:

    

    name = country.get("name", {}).get("common", "Unknown")
    capital = country.get("capital", ["Unknown"])[0] if country.get("capital") else "Unknown"
    region = country.get("region", "Unknown")
    
    currencies = list(country.get("currencies", {}).keys())
    currency = currencies[0] if currencies else "Unknown"


    weather_summary = {
        "avg_temp_max": None,
        "avg_temp_min": None,
        "total_precipitation": None
    }
    
    daily = weather.get("daily", {})
    if daily:

        max_temps = [t for t in daily.get("temperature_2m_max", []) if t is not None]
        min_temps = [t for t in daily.get("temperature_2m_min", []) if t is not None]
        precipitation = [p for p in daily.get("precipitation_sum", []) if p is not None]
        
        if max_temps:
            weather_summary["avg_temp_max"] = round(sum(max_temps) / len(max_temps), 2)
        if min_temps:
            weather_summary["avg_temp_min"] = round(sum(min_temps) / len(min_temps), 2)
        if precipitation:
            weather_summary["total_precipitation"] = round(sum(precipitation), 2)


    start_date = date_range["start_date"]
    end_date = date_range["end_date"]
    filtered_holidays = []
    
    for item in holidays.get("holidays", []):
        if isinstance(item, dict) and start_date <= item.get("date", "") <= end_date:
            filtered_holidays.append({
                "date": item.get("date"),
                "name": item.get("name"),
                "local_name": item.get("localName")
            })

    return {
        "job_id": job_id,
        "country_code": country_code,
        "country_name": name,
        "capital": capital,
        "region": region,
        "currency": currency,
        "date_range": date_range,
        "weather_summary": weather_summary,
        "holidays_in_range": filtered_holidays,
        "status": "PROCESSED"
    }