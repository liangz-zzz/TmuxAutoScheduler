from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

with open("requirements.txt", "r", encoding="utf-8") as fh:
    requirements = [line.strip() for line in fh if line.strip() and not line.startswith("#")]

setup(
    name="auto-trigger-system",
    version="2.0.0",
    author="Auto Trigger Team",
    author_email="",
    description="一个现代化的自动触发系统，用于处理基于时间调度的文件和自动化工作流",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/your-org/auto-trigger-system",
    packages=find_packages(),
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Intended Audience :: System Administrators",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Topic :: System :: Systems Administration",
        "Topic :: Software Development :: Libraries :: Python Modules",
        "Topic :: Utilities",
    ],
    python_requires=">=3.8",
    install_requires=[req for req in requirements if not req.startswith("pytest") and not req.startswith("black") and not req.startswith("flake8") and not req.startswith("mypy")],
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "pytest-cov>=4.0.0",
            "black>=22.0.0",
            "flake8>=5.0.0",
            "mypy>=1.0.0",
        ]
    },
    entry_points={
        "console_scripts": [
            "auto-trigger=core.auto_trigger_v2:main",
            "auto-trigger-scheduler=deployment.scheduler:main",
        ],
    },
    include_package_data=True,
    package_data={
        "config": ["*.yaml"],
        "deployment": ["*.sh", "*.txt"],
        "docs": ["*.md"],
    },
)