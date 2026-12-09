import os
import json
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

# API key .env file se aayegi
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

def analyze_resume(resume_text: str):
    prompt = f"""
    You are an expert ATS and Resume Writer. Analyze this resume text and provide result STRICTLY in JSON format.
    
    Structure:
    {{
      "overallScore": (number out of 100),
      "formattingScore": (number out of 100),
      "keywordsScore": (number out of 100),
      "impactScore": (number out of 100),
      "keywords": [ {{ "word": "Keyword Name", "found": true/false }} ],
      "suggestions": [ {{ "type": "error", "title": "Problem Title", "description": "What is wrong" }} ],
      "actionableSteps": [ "Action 1", "Action 2", "Action 3" ],
      "extractedSkills": [ "Skill 1", "Skill 2", "Skill 3" ] 
    }}
    
    IMPORTANT RULES FOR SKILLS:
    1. Extract ONLY the skills that are ACTUALLY WRITTEN in the resume. DO NOT invent.
    2. Extract a MAXIMUM of 15 skills. Do not exceed 15.
    
    Resume Text: {resume_text}
    """

    # Groq Model (llama3 bohot fast hai)
    chat_completion = client.chat.completions.create(
        messages=[{"role": "user", "content": prompt}],
        model="openai/gpt-oss-120b",
        temperature=0.1
    )

    response_text = chat_completion.choices[0].message.content
    response_text = response_text.replace("```json", "").replace("```", "").strip()
    
    return json.loads(response_text)