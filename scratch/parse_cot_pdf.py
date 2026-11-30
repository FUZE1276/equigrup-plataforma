import os
import fitz
import re
import json

base_dir = r"c:\Users\fuze1\Downloads\archivos_peojw\ANDRES LOPERA\ANDRES LOPERA\0.2. COTIZACIONES"

def extract_pdf_cotizaciones():
    pdf_files = [f for f in sorted(os.listdir(base_dir)) if f.endswith(".pdf")]
    cotizaciones = []
    
    for f in pdf_files:
        path = os.path.join(base_dir, f)
        doc = fitz.open(path)
        full_text = ""
        pages_text = []
        for p in doc:
            t = p.get_text()
            pages_text.append(t)
            full_text += f"\n--- PAGE {p.number+1} ---\n" + t
            
        # Extract doc info
        # Reference
        ref_match = re.search(r"Referencia:\s*([A-Za-z0-9\-\.\_]+(?:\s+REV\.?[0-9]+)?)", full_text, re.IGNORECASE)
        ref = ref_match.group(1).strip() if ref_match else f.split(" ")[0]
        
        # Date
        # e.g. Bucaramanga, agosto 14 de 2022 or Febrero 03 de 2025 or 22 de marzo de 2023 or 2022-08-14
        date_match = re.search(r"(?:Bucaramanga,?\s*)?([0-9]{1,2}\s+de\s+[a-zA-Z]+\s+de\s+[0-9]{4}|[a-zA-Z]+\s+[0-9]{1,2}\s+de\s+[0-9]{4}|FECHA:\s*[0-9]{1,2}\s+de\s+[a-zA-Z]+\s+de\s+[0-9]{4})", full_text, re.IGNORECASE)
        date_raw = date_match.group(1).replace("FECHA:", "").strip() if date_match else "No especificado"
        
        # Client
        # Look for Señores or client in filename
        client = "No especificado"
        client_match = re.search(r"Señores\s*\n\s*([^\n]+)", full_text, re.IGNORECASE)
        if client_match:
            client = client_match.group(1).strip()
        else:
            # Fallback to filename
            parts = f.split(",")
            if len(parts) > 1:
                client = parts[0].replace(ref, "").strip()
                
        # Warranty
        garantia = "No especificado"
        gar_match = re.search(r"Garant[ií]a:\s*([^\n\.]+)", full_text, re.IGNORECASE)
        if gar_match:
            garantia = gar_match.group(1).strip()
            
        # Delivery time / Duracion
        tiempo_entrega = "No especificado"
        t_match = re.search(r"(?:Tiempo de entrega|Plazo de entrega|Duraci[óo]n estimada|Vigencia de la oferta):\s*([^\n\.]+)", full_text, re.IGNORECASE)
        if t_match:
            tiempo_entrega = t_match.group(1).strip()
            
        # Payment terms
        cond_pago = "No especificado"
        pago_match = re.search(r"(?:Forma de pago|Condiciones de pago):\s*([^\n\.]+)", full_text, re.IGNORECASE)
        if pago_match:
            cond_pago = pago_match.group(1).strip()

        cotizaciones.append({
            "file": f,
            "ref": ref,
            "date_raw": date_raw,
            "client": client,
            "pages": len(doc),
            "garantia": garantia,
            "tiempo_entrega": tiempo_entrega,
            "cond_pago": cond_pago,
            "full_text": full_text
        })
        
    return cotizaciones

if __name__ == "__main__":
    cots = extract_pdf_cotizaciones()
    print(f"Extracted {len(cots)} cotizaciones.")
    for c in cots:
        print(f"{c['ref']} | Date: {c['date_raw']} | Client: {c['client'][:30]} | Pages: {c['pages']}")
