"""
XLSX Reader — Reads .xlsx files using only Python stdlib (zipfile + xml).
Handles both shared strings and inline strings formats.
No openpyxl needed.
"""
import zipfile
import xml.etree.ElementTree as ET
import re
import logging

logger = logging.getLogger(__name__)

NS = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


def _col_letter_to_index(col_str):
    """Convert column letter (A, B, ..., AA, AB...) to 0-based index."""
    result = 0
    for c in col_str:
        result = result * 26 + (ord(c.upper()) - ord('A') + 1)
    return result - 1


def _parse_cell_ref(ref):
    """Parse cell reference like 'A1' into (col_letter, row_number)."""
    match = re.match(r'^([A-Z]+)(\d+)$', ref)
    if match:
        return match.group(1), int(match.group(2))
    return None, None


def read_xlsx_file(filepath, sheet_index=0):
    """
    Read an xlsx file and return list of dicts (like csv.DictReader).
    Handles both shared strings and inline string formats.
    """
    try:
        z = zipfile.ZipFile(filepath, 'r')
    except Exception as e:
        logger.warning(f"Cannot open xlsx: {filepath}: {e}")
        return []

    # Load shared strings if available
    shared_strings = []
    try:
        ss_xml = z.read('xl/sharedStrings.xml')
        ss_root = ET.fromstring(ss_xml)
        for si in ss_root.findall('.//s:si', NS):
            # Concatenate all text fragments in <si>
            text_parts = []
            for t in si.findall('.//s:t', NS):
                if t.text:
                    text_parts.append(t.text)
            shared_strings.append(''.join(text_parts))
    except (KeyError, ET.ParseError):
        # No shared strings file — might use inline strings
        pass

    # Find the sheet file
    sheet_name = f'xl/worksheets/sheet{sheet_index + 1}.xml'
    try:
        sheet_xml = z.read(sheet_name)
    except KeyError:
        logger.warning(f"Sheet {sheet_name} not found in {filepath}")
        z.close()
        return []

    root = ET.fromstring(sheet_xml)
    all_rows = root.findall('.//s:row', NS)

    if not all_rows:
        z.close()
        return []

    def get_cell_value(cell):
        """Extract the value from a cell element."""
        cell_type = cell.get('t', '')
        v_el = cell.find('s:v', NS)

        # Inline string
        if cell_type == 'inlineStr':
            is_el = cell.find('s:is', NS)
            if is_el is not None:
                t_el = is_el.find('s:t', NS)
                return t_el.text if t_el is not None else ''
            return ''

        # No <is> but check for inline string without type attribute
        is_el = cell.find('s:is', NS)
        if is_el is not None:
            t_el = is_el.find('s:t', NS)
            return t_el.text if t_el is not None else ''

        if v_el is None:
            return ''

        value = v_el.text or ''

        # Shared string
        if cell_type == 's' and shared_strings:
            try:
                idx = int(value)
                return shared_strings[idx] if idx < len(shared_strings) else value
            except (ValueError, IndexError):
                return value

        # Number
        if cell_type == 'n' or (cell_type == '' and value):
            return value

        # Boolean, error, etc.
        return value

    # Parse header row
    header_row = all_rows[0]
    headers = {}
    for cell in header_row.findall('s:c', NS):
        ref = cell.get('r', '')
        col, _ = _parse_cell_ref(ref)
        if col:
            headers[col] = get_cell_value(cell)

    if not headers:
        z.close()
        return []

    # Parse data rows
    results = []
    for row_el in all_rows[1:]:
        row_data = {}
        for cell in row_el.findall('s:c', NS):
            ref = cell.get('r', '')
            col, _ = _parse_cell_ref(ref)
            if col and col in headers:
                header_name = headers[col]
                row_data[header_name] = get_cell_value(cell)

        # Only add if row has any data
        if any(v for v in row_data.values()):
            results.append(row_data)

    z.close()
    logger.info(f"  XLSX read: {filepath.split('/')[-1]} → {len(results)} rows, {len(headers)} columns")
    return results
