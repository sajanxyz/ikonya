"""Code generation, explanation, and execution tools."""

import time
import subprocess
import sys
import tempfile
import pyperclip
import pyautogui
from services.ai_client import get_ai_response

def generate_code(description: str) -> str:
    """Generate Python code based on description, copy to clipboard and paste."""
    prompt = f"Write production-ready Python code for: {description}. Return only code, no explanations."
    code = get_ai_response(prompt)
    pyperclip.copy(code.strip())
    time.sleep(0.3)
    pyautogui.hotkey('ctrl', 'v')
    return f"Code generated for: {description}\nCopied and pasted."

def explain_code() -> str:
    """Explain the currently selected code (copied via Ctrl+C)."""
    pyautogui.hotkey('ctrl', 'a')
    time.sleep(0.2)
    pyautogui.hotkey('ctrl', 'c')
    time.sleep(0.3)
    code = pyperclip.paste()
    if not code or len(code) < 10:
        return "No code selected. Highlight some code first."
    prompt = f"Explain this code in detail, as if teaching a beginner:\n\n{code}"
    return get_ai_response(prompt)

def execute_python_code(code: str = None) -> str:
    """Execute Python code (either passed as string or selected text)."""
    if not code:
        # Try to get selected code
        pyautogui.hotkey('ctrl', 'c')
        time.sleep(0.3)
        code = pyperclip.paste()
        if not code:
            return "No code provided or selected."
    try:
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write(code)
            tmp_path = f.name
        result = subprocess.run([sys.executable, tmp_path], capture_output=True, text=True, timeout=30)
        output = result.stdout if result.stdout else result.stderr
        if not output:
            output = "Code executed successfully (no output)."
        return f"Execution output:\n{output[:1000]}"
    except subprocess.TimeoutExpired:
        return "Execution timed out after 30 seconds."
    except Exception as e:
        return f"Execution error: {e}"
    finally:
        try:
            os.unlink(tmp_path)
        except:
            pass