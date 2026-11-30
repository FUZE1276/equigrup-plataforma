import os
import fitz
import docx
import openpyxl

base_dir = r"c:\Users\fuze1\Downloads\archivos_peojw\ANDRES LOPERA\ANDRES LOPERA"

def analyze():
    print("=== STARTING COMPLETE AUDIT OF ANDRES LOPERA ===")
    folders = [
        (".", "Root"),
        ("0.1. INFORMES TECNICOS", "Informes Tecnicos"),
        ("0.2. COTIZACIONES", "Cotizaciones"),
        ("0.3. PROCEDIMIENTOS", "Procedimientos")
    ]
    
    total_docs = 0
    for rel_folder, label in folders:
        folder_path = os.path.join(base_dir, rel_folder)
        items = [f for f in os.listdir(folder_path) if not f.startswith("~$") and not f.endswith(".tmp") and os.path.isfile(os.path.join(folder_path, f))]
        print(f"\n--- {label} ({rel_folder}) : {len(items)} files ---")
        for item in sorted(items):
            total_docs += 1
            file_path = os.path.join(folder_path, item)
            ext = os.path.splitext(item)[1].lower()
            size_kb = os.path.getsize(file_path) / 1024
            
            pages = 0
            summary = ""
            if ext == ".pdf":
                try:
                    d = fitz.open(file_path)
                    pages = len(d)
                    sample = " ".join(d[0].get_text().split())[:120]
                    summary = f"Pages: {pages} | {sample}"
                except Exception as e:
                    summary = f"PDF Error: {e}"
            elif ext == ".docx":
                try:
                    doc = docx.Document(file_path)
                    paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
                    sample = " ".join(" ".join(paras[:5]).split())[:120]
                    summary = f"Paras: {len(paras)} | {sample}"
                except Exception as e:
                    summary = f"DOCX Error: {e}"
            elif ext == ".xlsx":
                try:
                    wb = openpyxl.load_workbook(file_path, data_only=True, read_only=True)
                    summary = f"Sheets: {wb.sheetnames}"
                except Exception as e:
                    summary = f"XLSX Error: {e}"
            else:
                summary = f"Binary/Image ({ext})"
                
            print(f"[{item}] ({size_kb:.1f} KB) -> {summary}")

    print(f"\nTOTAL VALID FILES: {total_docs}")

if __name__ == "__main__":
    analyze()
