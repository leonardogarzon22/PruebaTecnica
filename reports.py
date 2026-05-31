from datetime import datetime, timezone
from typing import List, Dict, Any
from fpdf import FPDF

def generate_json_report(job_id: str, results: List[Dict[str, Any]], total_requested: int) -> Dict[str, Any]:
    processed = [r for r in results if r.get("status") == "PROCESSED"]
    failed = [r for r in results if r.get("status") == "FAILED"]
    
    status = "COMPLETED"
    if failed:
        status = "PARTIAL" if processed else "FAILED"

    return {
        "job_id": job_id,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "status": status,
        "summary": {
            "requested_countries": total_requested,
            "processed_countries": len(processed),
            "failed_countries": len(failed)
        },
        "country_details": results
    }

class PDFReport(FPDF):
    def header(self):
        self.set_fill_color(41, 128, 185)
        self.rect(0, 0, 210, 25, 'F')
        self.set_y(8)
        self.set_font("helvetica", "B", 18)
        self.set_text_color(255, 255, 255)
        self.cell(0, 10, "Reporte de Inteligencia de Países", align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_font("helvetica", "", 10)
        self.cell(0, 5, "AtlasFlow Serverless", align="C", new_x="LMARGIN", new_y="NEXT")
        self.ln(10)

    def footer(self):
        self.set_y(-15)
        self.set_font("helvetica", "I", 8)
        self.set_text_color(128, 128, 128)
        self.cell(0, 10, f"Página {self.page_no()}", align="C", new_x="LMARGIN", new_y="NEXT")

def generate_pdf_report(report_data: Dict[str, Any]) -> bytes:
    pdf = PDFReport()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    pdf.set_font("helvetica", "B", 10)
    pdf.set_text_color(80, 80, 80)
    pdf.cell(40, 6, "Job ID:", new_x="RIGHT")
    pdf.set_font("helvetica", "", 10)
    pdf.cell(0, 6, f"{report_data.get('job_id')}", new_x="LMARGIN", new_y="NEXT")
    
    pdf.set_font("helvetica", "B", 10)
    pdf.cell(40, 6, "Fecha y Hora (UTC):", new_x="RIGHT")
    pdf.set_font("helvetica", "", 10)
    pdf.cell(0, 6, f"{report_data.get('generated_at')}", new_x="LMARGIN", new_y="NEXT")
    
    pdf.set_font("helvetica", "B", 10)
    pdf.cell(40, 6, "Estado del Job:", new_x="RIGHT")
    pdf.set_font("helvetica", "B", 10)

    status = report_data.get('status', '')
    if status == 'COMPLETED':
        pdf.set_text_color(39, 174, 96)
    elif status == 'FAILED':
        pdf.set_text_color(192, 57, 43)
    else:
        pdf.set_text_color(243, 156, 18)
        
    pdf.cell(0, 6, f"{status}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)

    pdf.set_draw_color(200, 200, 200)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(8)

    for country in report_data.get("country_details", []):
        if country.get("status") == "FAILED":
            pdf.set_fill_color(231, 76, 60)
            pdf.set_text_color(255, 255, 255)
            pdf.set_font("helvetica", "B", 12)
            pdf.cell(0, 10, f" ERROR DE PROCESAMIENTO: {country.get('country_code')} ", border=1, fill=True, new_x="LMARGIN", new_y="NEXT")
            
            pdf.set_text_color(192, 57, 43)
            pdf.set_font("helvetica", "I", 10)
            pdf.cell(0, 8, f"Motivo: {country.get('error', 'Error desconocido')}", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(8)
            continue

        pdf.set_fill_color(44, 62, 80)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("helvetica", "B", 14)
        pdf.cell(0, 10, f" {country['country_name']} ({country['country_code']}) ", border=1, fill=True, new_x="LMARGIN", new_y="NEXT")
        
        pdf.set_fill_color(236, 240, 241)
        pdf.set_text_color(0, 0, 0)
        pdf.set_draw_color(189, 195, 199)
        pdf.set_font("helvetica", "B", 10)
        
        pdf.cell(63, 8, "Capital", border=1, fill=True)
        pdf.cell(63, 8, "Región", border=1, fill=True)
        pdf.cell(64, 8, "Moneda Local", border=1, fill=True, new_x="LMARGIN", new_y="NEXT")
        
        pdf.set_font("helvetica", "", 10)
        pdf.cell(63, 8, str(country.get('capital', 'N/A')), border=1, align="C")
        pdf.cell(63, 8, str(country.get('region', 'N/A')), border=1, align="C")
        pdf.cell(64, 8, str(country.get('currency', 'N/A')), border=1, align="C", new_x="LMARGIN", new_y="NEXT")
        
        pdf.ln(4)

        weather = country.get("weather_summary", {})
        pdf.set_font("helvetica", "B", 10)
        pdf.set_fill_color(236, 240, 241)
        
        pdf.cell(190, 8, "Resumen Climático del Periodo Solicitado", border=1, fill=True, align="C", new_x="LMARGIN", new_y="NEXT")
        
        pdf.cell(63, 8, "Temp. Máxima Promedio", border=1, fill=True)
        pdf.cell(63, 8, "Temp. Mínima Promedio", border=1, fill=True)
        pdf.cell(64, 8, "Precipitación Total", border=1, fill=True, new_x="LMARGIN", new_y="NEXT")

        pdf.set_font("helvetica", "", 10)
        t_max = weather.get('avg_temp_max')
        t_min = weather.get('avg_temp_min')
        precip = weather.get('total_precipitation')
        
        pdf.cell(63, 8, f"{t_max} °C" if t_max is not None else "N/A", border=1, align="C")
        pdf.cell(63, 8, f"{t_min} °C" if t_min is not None else "N/A", border=1, align="C")
        pdf.cell(64, 8, f"{precip} mm" if precip is not None else "N/A", border=1, align="C", new_x="LMARGIN", new_y="NEXT")
        
        pdf.ln(12)

    return bytes(pdf.output())