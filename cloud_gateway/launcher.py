"""Compatibility with the existing Render start command; run from repo root."""
import os
import sys

def main():
    os.execv(sys.executable, [sys.executable, "-m", "cloud_gateway.service"])
