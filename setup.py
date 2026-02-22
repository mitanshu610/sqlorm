from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

def read_requirements(filename):
    """Read requirements from file."""
    requirements = []
    with open(filename, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            requirements.append(line)
    return requirements

requirements = read_requirements("./requirements/requirements.txt")

setup(
    name="sqlorm",
    version="0.1.0",
    author="Mitanshu Bhatt",
    author_email="mitubhatt670@gmail.com",
    description="A Python library for genetic algorithms and AI",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/mitanshu610/sqlorm",
    packages=find_packages(),
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
    ],
    python_requires=">=3.8",
    install_requires=requirements,
)
