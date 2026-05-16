"""Minimal package setup for the Drone Ontology Connector SDK."""

from pathlib import Path

from setuptools import find_packages, setup

HERE = Path(__file__).resolve().parent

setup(
    name="drone-ontology-connector",
    version="0.1.0",
    description="Python Drone Connector SDK for the Drone Ontology SaaS MVP",
    long_description=(HERE / "README.md").read_text(encoding="utf-8")
    if (HERE / "README.md").exists()
    else "",
    long_description_content_type="text/markdown",
    url="https://github.com/your-org/drone-ontology-mvp",
    packages=find_packages(include=["drone_sdk", "drone_sdk.*"]),
    python_requires=">=3.9",
    install_requires=[
        "websockets>=12.0",
        "pydantic>=2.0",
    ],
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Topic :: Scientific/Engineering :: GIS",
    ],
)
