import subprocess
import sys

from setuptools import setup

REQUIRED = ["requests", "selenium"]


def install_dependencies():
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", *REQUIRED]
    )


if __name__ == "__main__":
    install_dependencies()
    setup(
        name="lisacrawler",
        version="1.0",
        description="LisaCrawler - website crawler and recon tool",
        py_modules=["lisacrawler"],
        packages=["Backend"],
        install_requires=REQUIRED,
        entry_points={
            "console_scripts": ["lisacrawler=lisacrawler:main"],
        },
        python_requires=">=3.8",
    )
