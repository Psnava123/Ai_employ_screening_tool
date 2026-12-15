from pypdf import PdfReader
import docx

def extract_text_from_file(uploaded_file):
    """
    Reads an uploaded file (PDF, DOCX, or TXT) and returns the plain text.
    Always returns a dictionary with:
    - success (True or False)
    - text (the extracted words)
    - error (message if something went wrong)
    """
    if uploaded_file is None:
        return {"success": False, "text": "", "error": "No file was uploaded."}
    try:
        if uploaded_file.name.endswith('.pdf'):
            reader = PdfReader(uploaded_file)
            text = ''
            for page in reader.pages:
                text += page.extract_text() + '\n'
            return {'success': True, 'text': text.strip(), 'error': None}

        elif uploaded_file.name.endswith('.docx'):
            doc = docx.Document(uploaded_file)
            text = ''
            for para in doc.paragraphs:
                text += para.text + '\n'
            return {'success': True, 'text': text.strip(), 'error': None}

        else:
            return {'success': False, 'text': None, 'error': 'Unsupported file type. Please upload a PDF, DOCX, or TXT file.'}

    except Exception as e:
        return {'success': False, 'text': None, 'error': str(e)}