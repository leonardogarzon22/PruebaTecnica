import json
import logging
import os
import boto3
from typing import Dict, Any, Sequence
from aws_durable_execution_sdk_python import DurableContext, StepContext, durable_execution, durable_step
from storage import S3Storage
import api
import processor
import reports

logger = logging.getLogger()
logger.setLevel(logging.INFO)
storage = S3Storage()

@durable_step
def fetch_country_metadata_step(context: StepContext, job_id: str, country_code: str) -> Dict[str, Any]:
    """Paso aislado para consultar REST Countries y persistir en Bronze."""
    logger.info(f"[{job_id}] [Step] Extrayendo metadatos base para: {country_code}")
    country_raw = api.fetch_country(country_code)
    storage.save_json(storage.bronze_api_path(job_id, country_code, "rest_countries"), country_raw)
    return country_raw

@durable_step
def fetch_weather_data_step(context: StepContext, job_id: str, country_code: str, lat: float, lon: float, start_date: str, end_date: str) -> Dict[str, Any]:
    """Paso aislado para consultar Open-Meteo y persistir en Bronze."""
    logger.info(f"[{job_id}] [Step] Extrayendo datos climáticos para: {country_code}")
    weather_raw = api.fetch_weather(lat, lon, start_date, end_date)
    storage.save_json(storage.bronze_api_path(job_id, country_code, "open_meteo"), weather_raw)
    return weather_raw

@durable_step
def fetch_holidays_data_step(context: StepContext, job_id: str, country_code: str, start_year: str) -> Dict[str, Any]:
    """Paso aislado para consultar Nager.Date y persistir en Bronze."""
    logger.info(f"[{job_id}] [Step] Extrayendo días festivos para: {country_code}")
    holidays_raw = api.fetch_holidays(start_year, country_code)
    storage.save_json(storage.bronze_api_path(job_id, country_code, "holidays"), holidays_raw)
    return holidays_raw

@durable_step
def generate_silver_data_step(context: StepContext, job_id: str, country_code: str, date_range: Dict[str, Any], country_raw: Dict[str, Any], weather_raw: Dict[str, Any], holidays_raw: Dict[str, Any]) -> Dict[str, Any]:
    """Paso aislado para transformar y estructurar la información en la Capa Silver."""
    if country_raw.get("error"):
        raise ValueError(f"Error obteniendo metadatos base: {country_raw.get('error')}")
    
    logger.info(f"[{job_id}] [Step] Consolidando datos en Capa Silver para: {country_code}")
    silver_data = processor.format_country_data(
        job_id, country_code, date_range, country_raw, weather_raw, holidays_raw
    )
    storage.save_json(storage.silver_path(job_id, country_code), silver_data)
    return silver_data


def map_country_item(ctx: DurableContext, item: Dict[str, Any], index: int, items: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    job_id = item.get("job_id")
    country_data = item.get("country", {})
    country_code = country_data.get("country_code")
    date_range = country_data.get("date_range", {})
    
    try:
        logger.info(f"[{job_id}] Iniciando sub-flujo distribuido para el país: {country_code}")
        start_year = date_range.get("start_date", "")[:4]

        country_raw = ctx.step(fetch_country_metadata_step(job_id, country_code))

        lat, lon = country_raw.get("latlng", [0, 0]) if not country_raw.get("error") else [0, 0]

        weather_raw = ctx.step(fetch_weather_data_step(
            job_id, country_code, lat, lon, date_range.get("start_date"), date_range.get("end_date")
        ))
        holidays_raw = ctx.step(fetch_holidays_data_step(job_id, country_code, start_year))
        silver_data = ctx.step(generate_silver_data_step(
            job_id, country_code, date_range, country_raw, weather_raw, holidays_raw
        ))
        
        return silver_data

    except Exception as e:
        logger.error(f"[{job_id}] Error crítico en la sub-orquestación de {country_code}: {e}")
        error_payload = {"job_id": job_id, "country_code": country_code, "status": "FAILED", "error": str(e)}
        storage.save_json(storage.error_path(job_id, country_code), error_payload)
        return error_payload

@durable_execution
def durable_pipeline(event: Dict[str, Any], context: DurableContext) -> Dict[str, Any]:
    job_id = event.get("job_id")
    countries = event.get("countries", [])
    report_format = event.get("report", {}).get("format", ["json", "pdf"])
    
    logger.info(f"[{job_id}] Iniciando pipeline durable para {len(countries)} países.")
    storage.save_json(storage.bronze_job_path(job_id), event)

    map_items = [{"job_id": job_id, "country": c} for c in countries]

    batch_result = context.map(map_items, map_country_item, name="process_countries_map")

    silver_results = []
    try:
        silver_results = batch_result.get_results()
        logger.info(f"[{job_id}] Resultados obtenidos con éxito mediante get_results(). Total: {len(silver_results)}")
    except Exception as e:
        logger.warning(f"[{job_id}] get_results() falló, aplicando estrategia de desempaquetado de respaldo: {e}")

    if not silver_results:
        raw_elements = []
        if hasattr(batch_result, 'all'):
            raw_elements = batch_result.all
        elif isinstance(batch_result, list):
            raw_elements = batch_result

        for item in raw_elements:
            if isinstance(item, dict):
                silver_results.append(item)
                continue
                
            extracted_val = None
            for attr in ['result', 'output', 'value', 'payload', 'data']:
                if hasattr(item, attr):
                    val = getattr(item, attr)
                    if callable(val) and attr == 'result':
                        try:
                            extracted_val = val()
                        except Exception:
                            pass
                    else:
                        extracted_val = val
                    if extracted_val is not None:
                        break

            if isinstance(extracted_val, dict):
                silver_results.append(extracted_val)
            elif hasattr(item, 'error') and item.error:
                silver_results.append({"status": "FAILED", "error": str(item.error)})
            else:
                silver_results.append({"status": "FAILED", "error": "No se pudo extraer el diccionario interno"})

    logger.info(f"[{job_id}] Fan-in completado con éxito. {len(silver_results)} países listos para la zona Golden.")

    final_report = reports.generate_json_report(job_id, silver_results, len(countries))
    storage.save_json(storage.golden_path(job_id, "report.json"), final_report)
    
    if "pdf" in report_format:
        pdf_bytes = reports.generate_pdf_report(final_report)
        storage.save_file(storage.golden_path(job_id, "report.pdf"), pdf_bytes)

    notification = {
        "event": "PIPELINE_COMPLETED",
        "job_id": job_id,
        "status": final_report["status"],
        "s3_report_path": storage.golden_path(job_id, "report.json")
    }
    storage.save_json(storage.golden_path(job_id, "notification_payload.json"), notification)
    
    return final_report


def api_starter_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    try:
        raw_body = event.get("body", "{}")
        body = json.loads(raw_body) if isinstance(raw_body, str) else raw_body
        job_id = body.get("job_id", "unknown")
        countries = body.get("countries", [])

        if not job_id or not countries:
            return {
                "statusCode": 400, 
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Falta job_id o countries"})
            }

        if len(countries) > 5:
            logger.warning(f"[{job_id}] Pipeline rechazado: {len(countries)} países exceden el límite de 5.")
            return {
                "statusCode": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({
                    "error": "Límite de países excedido",
                    "details": f"Se enviaron {len(countries)} países. El límite máximo permitido es de 5 países para evitar consumo excesivo."
                })
            }

        for index, item in enumerate(countries):
            date_range = item.get("date_range", {})
            start_date = date_range.get("start_date", "")
            end_date = date_range.get("end_date", "")
            country_code = item.get("country_code", f"Index_{index}")

            if start_date and end_date and start_date > end_date:
                logger.warning(f"[{job_id}] Pipeline rechazado: Rango inválido {start_date} > {end_date} en {country_code}.")
                return {
                    "statusCode": 400,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({
                        "error": "Rango inválido de fechas",
                        "details": f"La fecha de inicio ({start_date}) no puede ser mayor que la fecha de fin ({end_date}) para el país {country_code}."
                    })
                }

        worker_name = os.environ.get("WORKER_FUNCTION_NAME")
        lambda_client = boto3.client("lambda")
        lambda_client.invoke(
            FunctionName=f"{worker_name}:live",
            InvocationType="Event", 
            Payload=json.dumps(body)
        )

        return {
            "statusCode": 202,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({
                "message": "Pipeline de AtlasFlow iniciado correctamente en segundo plano.",
                "job_id": job_id
            })
        }
    except Exception as e:
        return {
            "statusCode": 500, 
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": str(e)})
        }