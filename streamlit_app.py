import streamlit as st
from src.utils.file_loader import extract_text_from_file
from src.utils.regex_helpers import extract_employee_details

st.set_page_config(page_title="Employee Screening Tool", layout="wide")
st.title("Project Employee Screening Tool")

# Section 1: Project Description (One-time input)
st.subheader("1. Project Description")
project_text = st.text_area(
    "Paste the project requirements and skills here:",
    height=150,
    placeholder="Example: Need a developer with Python, Java, and Web Dev skills..."
)

# Section 2: Employee Resume Upload
st.subheader("2. Upload Employee Resume")
uploaded_resume = st.file_uploader(
    "Choose a resume file",
    type=["pdf", "docx", "txt"]
)

# Parse file and extract contact details
if uploaded_resume is not None:
    st.info(f"File uploaded: **{uploaded_resume.name}**")
    
    result = extract_text_from_file(uploaded_resume)
    
    if result["success"]:
        st.success("Resume read successfully!")

        # Run our Regex helper on the extracted text
        details = extract_employee_details(result["text"])

        st.subheader("Extracted Employee Details (Regex)")
        col1, col2, col3 = st.columns(3)
        col1.write(f"**Email ID:** {details['email'] or 'Not Found'}")
        col2.write(f"**Phone Number:** {details['phone'] or 'Not Found'}")
        col3.write(f"**Employee ID:** {details['employee_id'] or 'Not Found'}")

        with st.expander("Click to see extracted resume text"):
            st.text(result["text"])
    else:
        st.error(result["error"])