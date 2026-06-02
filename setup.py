"""Package setup for StudyBuddy CLI."""

from setuptools import setup, find_packages

setup(
    name="studybuddy-cli",
    version="0.1.0",
    description="AI-powered flashcards and quizzes in your terminal.",
    author="Vivek Yadav",
    packages=find_packages(),
    python_requires=">=3.9",
    install_requires=[
        "openai>=1.0.0",
        "typer>=0.9.0",
        "rich>=13.0.0",
        "python-dotenv>=1.0.0",
    ],
    entry_points={
        "console_scripts": [
            "studybuddy=studybuddy.cli:app",
        ],
    },
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Environment :: Console",
        "Intended Audience :: Education",
    ],
)
