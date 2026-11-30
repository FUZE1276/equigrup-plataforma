import os
import re
import json
import fitz
import docx
import openpyxl

base_dir = r"c:\Users\fuze1\Downloads\archivos_peojw\ANDRES LOPERA\ANDRES LOPERA"

def parse_cotizaciones_excel():
    cot_dir = os.path.join(base_dir, "0.2. COTIZACIONES")
    xlsx_files = [f for f in os.listdir(cot_dir) if f.endswith(".xlsx")]
    results = []
    
    for f in xlsx_files:
        filepath = os.path.join(cot_dir, f)
        try:
            wb = openpyxl.load_workbook(filepath, data_only=True)
            info = {
                "file": f,
                "sheets": wb.sheetnames,
                "items": []
            }
            # Look for summary or APU sheets
            for sname in wb.sheetnames:
                ws = wb[sname]
                rows = list(ws.iter_rows(values_only=True))
                # Search for tables with item, description, unit, quantity, unit price, total price
                for r_idx, r in enumerate(rows):
                    if not r: continue
                    r_str = [str(c).strip() if c is not None else "" for c in r]
                    # Check for header
                    header_line = " ".join(r_str).lower()
                    if ("descrip" in header_line or "concepto" in header_line or "actividad" in header_line) and ("total" in header_line or "unitario" in header_line or "cant" in header_line):
                        # Potential header row!
                        col_desc = -1
                        col_cant = -1
                        col_unit = -1
                        col_vunit = -1
                        col_vtot = -1
                        for c_idx, cell in enumerate(r_str):
                            c_low = cell.lower()
                            if "descrip" in c_low or "concepto" in c_low or "actividad" in c_low:
                                col_desc = c_idx
                            elif "cant" in c_low or "cantidad" in c_low:
                                col_cant = c_idx
                            elif "unidad" in c_low or "und" in c_low:
                                col_unit = c_idx
                            elif "unit" in c_low:
                                col_vunit = c_idx
                            elif "total" in c_low:
                                col_vtot = c_idx
                                
                        if col_desc != -1 and (col_vtot != -1 or col_vunit != -1):
                            # Extract subsequent rows
                            for sub_r in rows[r_idx+1:]:
                                if not sub_r: continue
                                desc = str(sub_r[col_desc]).strip() if col_desc < len(sub_r) and sub_r[col_desc] is not None else ""
                                if not desc or desc.lower() in ["subtotal", "iva", "total", "none", "son:"]:
                                    continue
                                cant = sub_r[col_cant] if col_cant != -1 and col_cant < len(sub_r) else ""
                                unit = sub_r[col_unit] if col_unit != -1 and col_unit < len(sub_r) else ""
                                vunit = sub_r[col_vunit] if col_vunit != -1 and col_vunit < len(sub_r) else ""
                                vtot = sub_r[col_vtot] if col_vtot != -1 and col_vtot < len(sub_r) else ""
                                
                                if vtot or vunit:
                                    info["items"].append({
                                        "sheet": sname,
                                        "row": r_idx,
                                        "desc": desc,
                                        "cant": cant,
                                        "unit": unit,
                                        "vunit": vunit,
                                        "vtot": vtot
                                    })
            results.append(info)
        except Exception as e:
            print(f"Error parsing {f}: {e}")
    return results

if __name__ == "__main__":
    res = parse_cotizaciones_excel()
    print(f"Parsed {len(res)} excel cotizaciones. Found items in {sum(1 for r in res if len(r['items']) > 0)} files.")
    for r in res[:5]:
        print(f"File: {r['file']}, Items: {len(r['items'])}")
        if r['items']:
            print("  Sample item:", r['items'][0])
