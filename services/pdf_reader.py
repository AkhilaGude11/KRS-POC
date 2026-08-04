import fitz


def extract_text_from_pdf(file_path):
    """
    Extract text from all pages of a PDF file.
    
    Args:
        file_path (str): Path to the PDF file
    
    Returns:
        str: Extracted text from all pages in reading order
    """
    doc = fitz.open(file_path)
    text = ""
    
    for page_num in range(len(doc)):
        page = doc[page_num]
        text += page.get_text()
    
    doc.close()
    
    return text
