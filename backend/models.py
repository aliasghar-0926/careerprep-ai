from sqlalchemy import Column, Integer, String, ForeignKey, Text
from sqlalchemy.orm import relationship
from database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True,autoincrement=True)
    name = Column(String(100), index=True)
    email = Column(String(100), unique=True, index=True)
    password = Column(String(100))

    cvs = relationship("CVRecord", back_populates="owner")
    interviews = relationship("InterviewRecord", back_populates="owner")

class CVRecord(Base):
    __tablename__ = "cv_records"
    id = Column(Integer, primary_key=True, index=True,autoincrement=True)
    user_email = Column(String(100), ForeignKey("users.email"))
    overall_score = Column(Integer)
    skills = Column(Text)
    full_analysis = Column(Text)

    owner = relationship("User", back_populates="cvs")

class InterviewRecord(Base):
    __tablename__ = "interview_records"
    id = Column(Integer, primary_key=True, index=True,autoincrement=True)
    user_email = Column(String(100), ForeignKey("users.email"))
    role = Column(String(100))
    date = Column(String(50))
    overall_score = Column(Integer)
    feedback = Column(Text)

    owner = relationship("User", back_populates="interviews")