import subprocess
import sys
import os

def main():
    print("=========================================")
    print("          RepairClock Launcher          ")
    print("=========================================")
    
    # 1. Initialize virtual env check
    venv_python = os.path.join("venv", "Scripts", "python.exe")
    if not os.path.exists(venv_python):
        # fallback to standard python
        venv_python = "python"
        print("[!] Virtual environment not found at ./venv. Falling back to system python.")
    
    # 2. Run Database Setup
    print("\n[+] Setting up database and seeding jurisdiction rules...")
    db_setup_res = subprocess.run([venv_python, "backend/database_setup.py"])
    if db_setup_res.returncode != 0:
        print("[!] Error: Database setup failed.")
        sys.exit(1)
        
    # 3. Start FastAPI Server
    print("\n[+] Starting FastAPI Web Application (served at http://127.0.0.1:8000/)...")
    print("[+] Press Ctrl+C to stop.")
    
    # Launch main fastapi app
    try:
        subprocess.run([venv_python, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8000"])
    except KeyboardInterrupt:
        print("\n[+] Server stopped. Thank you for using RepairClock!")

if __name__ == "__main__":
    main()
