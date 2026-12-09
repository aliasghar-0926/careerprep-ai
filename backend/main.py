from fastapi import FastAPI, Depends, UploadFile, File, HTTPException, Form
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List
from datetime import datetime
import io
import json
import pdfplumber
import os
from dotenv import load_dotenv
from groq import Groq

import models
from database import engine, get_db, SessionLocal
from ai_service import analyze_resume

load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# Database tables create karna
models.Base.metadata.create_all(bind=engine)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Data Models (Pydantic) ---
class SignupData(BaseModel):
    name: str
    email: str
    password: str

class LoginData(BaseModel):
    email: str
    password: str

class SkillData(BaseModel):
    skills: List[str]

class InterviewSetup(BaseModel):
    role: str
    difficulty: str
    skills: List[str]

class InterviewResult(BaseModel):
    role: str
    difficulty: str
    history: List[dict]
    email: str

# --- Routes ---

@app.post("/api/signup")
def signup(data: SignupData, db: Session = Depends(get_db)):
    existing_user = db.query(models.User).filter(models.User.email == data.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    new_user = models.User(name=data.name, email=data.email, password=data.password)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return {"message": "Account created successfully"}

@app.post("/api/login")
def login(data: LoginData, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == data.email).first()
    if not user or user.password != data.password:
        raise HTTPException(status_code=400, detail="Invalid email or password")
    
    return {"message": "Login successful", "user": {"name": user.name, "email": user.email}}

@app.post("/api/analyze")
async def analyze_cv(email: str = Form(...), file: UploadFile = File(...), db: Session = Depends(get_db)):
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")
    
    try:
        content = await file.read()
        text = ""
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for page in pdf.pages:
                extracted = page.extract_text()
                if extracted:
                    text += extracted + "\n"
        
        if not text.strip():
            raise HTTPException(status_code=400, detail="Could not extract text from PDF")

        result = analyze_resume(text)
        
        # Database mein save karein
        skills_str = ", ".join(result.get("extractedSkills", []))
        new_cv = models.CVRecord(
            user_email=email,
            overall_score=result.get("overallScore", 0),
            skills=skills_str,
            full_analysis=json.dumps(result)
        )
        db.add(new_cv)
        db.commit()
        
        return result

    except Exception as e:
        print("Error:", e)
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/generate-jobs")
async def generate_jobs(data: SkillData):
    try:
        skills_text = ", ".join(data.skills)
        prompt = f"""
        You are an expert Career Advisor. Analyze the following skills: {skills_text}.
        Suggest a list of relevant job roles based on these skills. Provide at least 5 jobs, but you can provide more if relevant.
        
        Provide the result STRICTLY in JSON format.
        
        Structure:
        {{
          "jobs": [
            {{
              "id": (number),
              "title": "Job Title",
              "company": "Top Pakistani Company",
              "type": "Full-time / Remote / Hybrid",
              "salary": "PKR 60k - 150k",
              "match": (number between 40 and 98 based on how well skills match),
              "logo": "First letter of company",
              "tags": ["Skill 1", "Skill 2", "Skill 3"],
              "experience_analysis": "A short 1-2 line paragraph explaining why the user's CV experience matches this job OR what they are missing."
            }}
          ]
        }}
        
        IMPORTANT RULES:
        1. Provide AT LEAST 5 jobs.
        2. Match percentage MUST be calculated based on the user's skills.
        3. In "experience_analysis", be specific about what in their CV (based on the skills) makes them a fit or not.
        """
        
        chat_completion = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="openai/gpt-oss-120b",
            temperature=0.1
        )
        
        response_text = chat_completion.choices[0].message.content
        response_text = response_text.replace("```json", "").replace("```", "").strip()
        
        json_data = json.loads(response_text)
        return json_data
        
    except Exception as e:
        print("Error:", e)
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/mock-interview")
async def mock_interview(data: InterviewSetup):
    try:
        num_questions = 5
        if data.difficulty == "Medium":
            num_questions = 10
        elif data.difficulty == "Hard":
            num_questions = 15

        skills_text = ", ".join(data.skills)
        
        prompt = f"""
        You are an expert HR and Technical Interviewer. 
        The candidate is applying for the role of: {data.role}
        Their skills include: {skills_text}
        The interview difficulty is: {data.difficulty}
        
        Generate exactly {num_questions} interview questions based on their skills and the job role.
        The questions should match the {data.difficulty} difficulty level.
        - Easy: Basic concepts, simple definitions.
        - Medium: Practical scenarios, problem-solving.
        - Hard: Complex architecture, deep technical knowledge, edge cases.
        
        Provide the result STRICTLY as a JSON array of strings. 
        Do NOT include any markdown, numbering, or extra text. Just the array.
        Example format:
        ["Question 1 here?", "Question 2 here?", "Question 3 here?"]
        """
        
        chat_completion = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="openai/gpt-oss-120b",
            temperature=0.7
        )
        
        response_text = chat_completion.choices[0].message.content
        response_text = response_text.replace("```json", "").replace("```", "").strip()
        
        questions = json.loads(response_text)
        return {"questions": questions}
        
    except Exception as e:
        print("Error:", e)
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/evaluate-interview")
async def evaluate_interview(data: InterviewResult, db: Session = Depends(get_db)):
    try:
        prompt = f"""
        You are an expert HR Manager. Evaluate this candidate's interview for the {data.role} position ({data.difficulty} difficulty).
        
        Transcript:
        {data.history}
        
        Provide the result STRICTLY in JSON format:
        {{
          "overallScore": (number out of 100),
          "communicationScore": (number out of 100),
          "technicalScore": (number out of 100),
          "problemSolvingScore": (number out of 100),
          "strengths": ["Strength 1", "Strength 2"],
          "improvements": ["Improvement 1", "Improvement 2"]
        }}
        """
        
        chat_completion = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="openai/gpt-oss-120b",
            temperature=0.3
        )
        
        response_text = chat_completion.choices[0].message.content
        response_text = response_text.replace("```json", "").replace("```", "").strip()
        score_data = json.loads(response_text)
        
        # Database mein save karein
        new_interview = models.InterviewRecord(
            user_email=data.email,
            role=data.role,
            date=datetime.now().strftime("%b %d, %Y"),
            overall_score=score_data.get("overallScore", 0),
            feedback=json.dumps(score_data)
        )
        db.add(new_interview)
        db.commit()
        
        return score_data
        
    except Exception as e:
        print("Error:", e)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/dashboard-data")
def get_dashboard_data(email: str, db: Session = Depends(get_db)):
    latest_cv = db.query(models.CVRecord).filter(models.CVRecord.user_email == email).order_by(models.CVRecord.id.desc()).first()
    interviews = db.query(models.InterviewRecord).filter(models.InterviewRecord.user_email == email).order_by(models.InterviewRecord.id.desc()).all()
    
    return {
        "cv": json.loads(latest_cv.full_analysis) if latest_cv else None,
        "interviews": [{"id": i.id, "role": i.role, "date": i.date, "score": i.overall_score} for i in interviews]
    }