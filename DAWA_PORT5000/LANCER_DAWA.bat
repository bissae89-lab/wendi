@echo off
title DAWA — Douala AI Waze Alternative
color 0A
echo.
echo  ============================================================
echo    DAWA — Douala AI Waze Alternative  v3.0
echo    IA locale  NLP  LSTM  A*  0 FCFA/mois
echo  ============================================================
echo.
cd /d "%~dp0"
echo [1/2] Installation des dependances...
pip install flask flask-cors --quiet
echo.
echo [2/2] Demarrage du serveur sur le port 5000...
echo.
echo  Interface : http://localhost:5000
echo  Pour URL publique : ouvrir un autre terminal et taper :  ngrok http 5000
echo.
python app.py
pause
