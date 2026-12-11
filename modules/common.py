import io, os, re, time, hashlib, json, math
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
import pandas as pd
import requests
from bs4 import BeautifulSoup
import streamlit as st
from sqlalchemy import text
from config import engine, SESSION, get_with_retry
GARUDA_BASE = "https://garuda.kemdiktisaintek.go.id"
OPENALEX_API = "https://api.openalex.org"

