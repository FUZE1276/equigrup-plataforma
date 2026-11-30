import os
import fitz
import docx
import re
import json

inf_dir = r"c:\Users\fuze1\Downloads\archivos_peojw\ANDRES LOPERA\ANDRES LOPERA\0.1. INFORMES TECNICOS"

def analyze_informes():
    files = [f for f in sorted(os.listdir(inf_dir)) if not f.startswith("~$") and not f.endswith(".tmp")]
    print(f"Total files in INFORMES TECNICOS: {len(files)}")
    
    informes = []
    for f in files:
        path = os.path.join(inf_dir, f)
        ext = os.path.splitext(f)[1].lower()
        
        full_text = ""
        pages_count = 1
        
        if ext == ".pdf":
            try:
                doc = fitz.open(path)
                pages_count = len(doc)
                for p in doc:
                    full_text += f"\n--- PAGE {p.number+1} ---\n" + p.get_text()
            except Exception as e:
                full_text = f"ERROR: {e}"
        elif ext == ".docx":
            try:
                doc = docx.Document(path)
                # Count sections/tables/paragraphs
                for p in doc.paragraphs:
                    full_text += p.text + "\n"
                for t in doc.tables:
                    for row in t.rows:
                        full_text += " | ".join([c.text.strip().replace("\n", " ") for c in row.cells]) + "\n"
                pages_count = 1 # Approximation for docx
            except Exception as e:
                full_text = f"ERROR: {e}"
        elif ext in [".jpg", ".jpeg"]:
            full_text = "REGISTRO FOTOGRAFICO / IMAGEN"
            pages_count = 1
            
        # Metadata extraction
        # Reference/Code
        code_match = re.search(r"(EG[0-9]{2}\-[0-9]{3,4}[A-Z]?(?:\s+REV\.?[0-9]+)?)", f, re.IGNORECASE)
        code = code_match.group(1) if code_match else f.split(" ")[0]
        
        # Client
        # Look in filename and text
        client = "No especificado"
        for candidate in ["ARCELORMITTAL", "CONFIPETROL", "CENIT", "ECOPETROL", "SIERRACOL", "VEOLIA FEMSA", "SIEMENS", "MAGNEX", "INEMEC", "ITALCO", "SINTEMAR", "PAZ DEL RIO", "SPPB", "PUERTO BAHIA", "IMR", "TGI", "INGCON"]:
            if candidate in f.upper() or candidate in full_text[:1000].upper():
                client = candidate
                break
                
        # Date
        date_match = re.search(r"([0-9]{1,2}\s+de\s+[a-zA-Z]+\s+de\s+[0-9]{4}|[a-zA-Z]+\s+[0-9]{1,2}\s+de\s+[0-9]{4}|[0-9]{4}\-[0-9]{2}\-[0-9]{2}|[0-9]{2}\/[0-9]{2}\/[0-9]{2,4})", full_text[:2000], re.IGNORECASE)
        date_raw = date_match.group(1) if date_match else "No especificado"
        
        informes.append({
            "file": f,
            "ext": ext,
            "code": code,
            "client": client,
            "date_raw": date_raw,
            "pages": pages_count,
            "text_len": len(full_text),
            "sample": " ".join(full_text[:300].split())
        })
        
    return informes

if __name__ == "__main__":
    infs = analyze_informes()
    print("\n--- SAMPLE INFORMES EXTRACTED ---")
    for inf in infs[:25]:
        print(f"[{inf['code']}] {inf['file'][:45]} | Ext: {inf['ext']} | Pages: {inf['pages']} | Client: {inf['client']} | Date: {inf['date_raw']}")
