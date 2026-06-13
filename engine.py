import os
import urllib.request
import zipfile
import io
import dotenv
import subprocess  # For running test commands
import shutil      # For creating file backups
import ast         # For checking code syntax
from typing import Dict, List

try:
    env_vals = dotenv.dotenv_values(".env")
except Exception:
    env_vals = {}

try:
    from google import genai
    from google.genai import types
    _use_new_sdk = True
except ImportError:
    try:
        import google.generativeai as legacy_genai
        _use_new_sdk = False
    except ImportError:
        _use_new_sdk = False

def generate_gemini_content(prompt: str) -> str:
    global env_vals
    try:
        if os.path.exists(".env"):
            env_vals = dotenv.dotenv_values(".env")
    except Exception:
        pass
        
    gemini_key = env_vals.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if not gemini_key:
        return "Error: GEMINI_API_KEY is missing from your configuration. Please check your .env file."

    if _use_new_sdk:
        try:
            client = genai.Client(api_key=gemini_key)
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.0)
            )
            return response.text
        except Exception as e:
            return "Error using google-genai SDK: " + str(e)
    else:
        try:
            legacy_genai.configure(api_key=gemini_key)
            model = legacy_genai.GenerativeModel('gemini-2.5-flash')
            response = model.generate_content(
                prompt,
                generation_config={"temperature": 0.0}
            )
            return response.text
        except Exception as e:
            return "Error using google-generativeai SDK: " + str(e)

# ---------------------------
# NEW: Signature-change detection helpers (non-invasive additions)
# ---------------------------

def extract_python_symbols(file_content: str) -> dict:
    """
    Extract functions, classes, imports and function calls.
    """
    try:
        tree = ast.parse(file_content)
    except Exception:
        return {
            "functions": [],
            "classes": [],
            "imports": [],
            "calls": []
        }

    functions = []
    classes = []
    imports = []
    calls = []

    for node in ast.walk(tree):

        if isinstance(node, ast.FunctionDef):
            functions.append({
                "name": node.name,
                "args": len(node.args.args),
                "lineno": getattr(node, "lineno", None),
                "end_lineno": getattr(node, "end_lineno", None)
            })

        elif isinstance(node, ast.ClassDef):
            classes.append(node.name)

        elif isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)

        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)

        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                calls.append(node.func.id)

    return {
        "functions": functions,
        "classes": classes,
        "imports": imports,
        "calls": calls
    }

def compare_function_signatures(
    original_content: str,
    proposed_content: str
):
    """
    Detects if a function signature changed.
    """

    old_symbols = extract_python_symbols(original_content)
    new_symbols = extract_python_symbols(proposed_content)

    old_funcs = {
        f["name"]: f["args"]
        for f in old_symbols["functions"]
    }

    new_funcs = {
        f["name"]: f["args"]
        for f in new_symbols["functions"]
    }

    changes = []

    for func_name in old_funcs:

        if func_name not in new_funcs:
            changes.append(
                f"Function removed: {func_name}"
            )
            continue

        if old_funcs[func_name] != new_funcs[func_name]:

            changes.append(
                f"Signature changed: "
                f"{func_name} "
                f"({old_funcs[func_name]} args → "
                f"{new_funcs[func_name]} args)"
            )

    return changes

def _get_function_source_from_content(source: str, func_name: str) -> str:
    """
    Attempt to extract the original function source from `source` by name.
    Returns the source snippet or empty string if not found.
    """
    try:
        tree = ast.parse(source)
    except Exception:
        return ""

    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == func_name:
            # Use lineno and end_lineno if available (Python 3.8+)
            lineno = getattr(node, "lineno", None)
            end_lineno = getattr(node, "end_lineno", None)
            if lineno and end_lineno:
                lines = source.splitlines()
                # ast line numbers are 1-based
                snippet = "\n".join(lines[lineno - 1:end_lineno])
                return snippet
            else:
                # Fallback: attempt to reconstruct signature only
                args = [a.arg for a in node.args.args]
                sig = f"def {node.name}({', '.join(args)}):"
                return sig + "\n    # original implementation not available"
    return ""

# ---------------------------
# Existing functions (unchanged)
# ---------------------------

def analyze_github_repo(repo_url: str, user_query: str) -> str:
    repo_name = repo_url.split("/")[-1].replace(".git", "")
    target_dir = "./cloned_repos/" + repo_name
    
    if not os.path.exists(target_dir):
        zip_url = repo_url.rstrip("/") + "/archive/refs/heads/main.zip"
        try:
            with urllib.request.urlopen(zip_url) as response:
                with zipfile.ZipFile(io.BytesIO(response.read())) as zip_ref:
                    zip_ref.extractall("./cloned_repos")
                    extracted_folder = "./cloned_repos/" + zip_ref.namelist()[0].split('/')[0]
                    os.rename(extracted_folder, target_dir)
        except Exception:
            try:
                zip_url = repo_url.rstrip("/") + "/archive/refs/heads/master.zip"
                with urllib.request.urlopen(zip_url) as response:
                    with zipfile.ZipFile(io.BytesIO(response.read())) as zip_ref:
                        zip_ref.extractall("./cloned_repos")
                        extracted_folder = "./cloned_repos/" + zip_ref.namelist()[0].split('/')[0]
                        os.rename(extracted_folder, target_dir)
            except Exception as clone_err:
                return "Error: Could not retrieve repository ZIP archive. Details: " + str(clone_err)

    codebase_payload = ""
    for root, dirs, files in os.walk(target_dir):
        dirs[:] = [d for d in dirs if d not in ['.git', '__pycache__', 'node_modules', 'venv', 'env', 'tests', 'docs', 'examples']]
        for file in files:
            if file.endswith(('.py', '.js', '.ts')):
                file_path = os.path.join(root, file)
                rel_path = os.path.relpath(file_path, target_dir)
                try:
                    with open(file_path, 'r', errors='ignore', encoding='utf-8') as f:
                        codebase_payload += "\n\n=== FILE PATH: " + rel_path + " ===\n" + f.read()
                except Exception:
                    continue

    prompt_lines = [
        "You are an expert, scannable software architecture maps engine called Mentor.",
        f'The engineer needs to trace system flows to address this specific issue: "{user_query}"',
        "",
        "THE CODEBASE FILES:",
        codebase_payload,
        "",
        "CRITICAL BEHAVIORAL CONTROLS:",
        "1. VISUAL SCRIPTER: Avoid massive paragraphs or dense text walls. Use clean Markdown tables, comparison metrics, or bullet points.",
        "2. ANTI-HALLUCINATION: Do NOT guess single-line numbers. If you specify a file segment, provide a unique code anchor or function signature instead of arbitrary ranges.",
        "3. PIECEWISE ANALYSIS: Treat components relative to system architecture data flows.",
        "",
        "CRITICAL FORMATTING INSTRUCTION: You must separate your response into two distinct sections using the exact divider line ===MERMAID_DIVIDER_LINE_TOKEN=== below.",
        "",
        "Section 1 layout to generate:",
        "# 🎯 Your Action Roadmap",
        'Write a clear direct blueprint explaining exactly where data enters and how it flows through the components. Start directly with "Your data enters..."',
        "",
        "## ⚠️ Structural Risks & Considerations",
        "Detail what data structures or logic branches might be altered if changed incorrectly.",
        "",
        "## 🛠️ Impacted Files Breakdown",
        "Provide a file-by-file breakdown using this layout:",
        "* **File Path:** [Insert path]",
        "* **Target Component:** [Insert class name, function name, or anchor code snippet]",
        "* **Explanation:** Action directive for the logic modification.",
        "* ❌ **Original Code:**",
        "  ```python",
        "  # Code snippet",
        "  ```",
        "* ✅ **Proposed Staging Update:**",
        "  ```python",
        "  # Updated snippet",
        "  ```",
        "",
        "===MERMAID_DIVIDER_LINE_TOKEN===",
        "graph TD",
        "[Generate a clean flowchart detailing ONLY the actual code files involved in the fix. Use simple paths mapped to your real file strings, such as A[path/file1.py] --> B[path/file2.py]. Do NOT wrap this flowchart inside markdown code blocks and do NOT add text labels to arrows.]"
    ]
    prompt = "\n".join(prompt_lines)
    return generate_gemini_content(prompt)

def analyze_single_file(repo_url: str, file_path: str, user_question: str) -> str:
    if file_path == "GLOBAL_CONTEXT_LAYER":
        global_lines = [
            "You are a sharp, over-the-shoulder Senior Engineering Mentor talking directly to the engineer at the desk.",
            "Answer their architectural or strategy question directly.",
            'Use direct, second-person language ("You should do X", "Your next step is Y").',
            "",
            "QUESTION: " + user_question
        ]
        return generate_gemini_content("\n".join(global_lines))
    
    repo_name = repo_url.split("/")[-1].replace(".git", "")
    target_repo_dir = "./cloned_repos/" + repo_name
    target_clean_name = file_path.replace("\\", "/").split("/")[-1].lower().strip()
    
    actual_file_content = ""
    resolved_path = ""
    
    for root, dirs, files in os.walk(target_repo_dir):
        for f in files:
            if target_clean_name in f.lower() or f.lower() in target_clean_name:
                if f.endswith(('.py', '.js', '.ts')):
                    full_path = os.path.join(root, f)
                    try:
                        with open(full_path, 'r', errors='ignore', encoding='utf-8') as src_f:
                            actual_file_content = src_f.read()
                            resolved_path = os.path.relpath(full_path, target_repo_dir)
                            break
                    except Exception:
                        continue
        if actual_file_content:
            break

    if not actual_file_content:
        return "Error: Could not locate code content for '" + file_path + "' inside stored workspace directories."

    local_lines = [
        "You are an invisible background helper engine.",
        "",
        "FILE PATH: " + resolved_path,
        "",
        "FILE CODE CONTENT:",
        actual_file_content,
        "",
        "DEVELOPER'S REQUEST: " + user_question,
        "",
        "OUTPUT REQUIREMENT:",
        "Immediately provide the exact modifications needed."
    ]
    return generate_gemini_content("\n".join(local_lines))

def find_local_file_path(repo_url: str, file_path: str) -> str:
    """Helper function needed inside engine to locate files on disk."""
    repo_name = repo_url.split("/")[-1].replace(".git", "")
    target_repo_dir = "./cloned_repos/" + repo_name
    target_clean_name = file_path.replace("\\", "/").split("/")[-1].lower().strip()
    
    for root, dirs, files in os.walk(target_repo_dir):
        for f in files:
            if target_clean_name in f.lower() or f.lower() in target_clean_name:
                if f.endswith(('.py', '.js', '.ts', '.go', '.rs')):
                    return os.path.join(root, f)
    return ""

def simulate_code_execution(repo_url: str, file_path: str, proposed_content: str) -> dict:
    """
    Universal Polyglot Staging Sandbox: Uses lightning-fast compiler validation
    instead of heavy test runners to eliminate KeyboardInterrupts entirely.
    """
    # --- LAYER 1: DETERMINISTIC AST CHECK ---
    if file_path.endswith('.py'):
        try:
            ast.parse(proposed_content)
        except SyntaxError as e:
            clean_syntax_error = (
                f"🔴 SYNTAX ERROR FOUND BY COMPILER LAYER:\n"
                f"📍 File: {file_path}\n"
                f"📍 Line: {e.lineno}\n"
                f"❌ Error: {e.msg}\n"
                f"🛠️ Fix: Ensure proper syntax and brackets on or around line {e.lineno}."
            )
            return {"valid": False, "error": clean_syntax_error}

    repo_name = repo_url.split("/")[-1].replace(".git", "")
    target_repo_dir = os.path.abspath("./cloned_repos/" + repo_name)
    resolved_full_path = find_local_file_path(repo_url, file_path)
    
    if not resolved_full_path:
        return {"valid": True, "error": None}
        
    backup_path = resolved_full_path + ".bak"
    shutil.copyfile(resolved_full_path, backup_path)
    
    try:
        with open(resolved_full_path, 'w', encoding='utf-8') as f:
            f.write(proposed_content)

        # ---------------------------
        # NEW: Signature-change detection (non-invasive)
        # ---------------------------
        # Read original content from backup and compare signatures before proceeding.
        try:
            with open(backup_path, "r", encoding="utf-8") as f:
                original_content = f.read()
        except Exception:
            original_content = ""

        signature_changes = compare_function_signatures(
            original_content,
            proposed_content
        )

        if signature_changes:
            # Build a developer-friendly, actionable warning for each change.
            formatted_changes = []

            for change in signature_changes:

                if "Function removed:" in change:

                    func_name = change.replace(
                        "Function removed:",
                        ""
                    ).strip()

                    # Try to extract the original implementation if available
                    original_impl = _get_function_source_from_content(original_content, func_name)
                    original_impl_block = ""
                    if original_impl:
                        original_impl_block = f"\n\n⚠️ Original Implementation:\n\n```python\n{original_impl}\n```\n"
                    else:
                        original_impl_block = ""

                    formatted_changes.append(
                        f"""
🔴 CHANGE IMPACT DETECTED

📍 File: {file_path}

❌ Function Removed:
{func_name}
{original_impl_block}
⚠️ Why This Is Risky:
This function existed in the previous version of the file but is missing in the proposed change. Other modules may still call or import this function.

🛠️ Suggested Fix:
If the removal was accidental, restore the original function (see original implementation above).
If the removal was intentional:
• Search for all callers of {func_name}
• Update dependent modules to use the new API
• Verify no imports reference this symbol

🔥 Risk Level: HIGH
"""
                    )

                elif "Signature changed:" in change:
                    # Example change string: "Signature changed: get_user (1 args → 2 args)"
                    try:
                        parts = change.replace("Signature changed:", "").strip()
                        func_part, args_part = parts.split(" ", 1)
                        func_name = func_part.strip()
                    except Exception:
                        func_name = change
                    # Attempt to show previous and new signatures
                    old_sig = ""
                    new_sig = ""
                    try:
                        old_symbols = extract_python_symbols(original_content)
                        new_symbols = extract_python_symbols(proposed_content)
                        old_map = {f["name"]: f for f in old_symbols["functions"]}
                        new_map = {f["name"]: f for f in new_symbols["functions"]}
                        if func_name in old_map:
                            old_args = old_map[func_name]["args"]
                            old_sig = f"{func_name}({', '.join(['arg'+str(i+1) for i in range(old_args)])})"
                        if func_name in new_map:
                            new_args = new_map[func_name]["args"]
                            new_sig = f"{func_name}({', '.join(['arg'+str(i+1) for i in range(new_args)])})"
                    except Exception:
                        old_sig = ""
                        new_sig = ""

                    old_block = f"Previous:\n{old_sig}\n" if old_sig else ""
                    new_block = f"New:\n{new_sig}\n" if new_sig else ""

                    formatted_changes.append(
                        f"""
🔴 CHANGE IMPACT DETECTED

📍 File: {file_path}

❌ Function Signature Changed:
{func_name}

{old_block}{new_block}
⚠️ Why This Is Risky:
Existing callers may still provide the previous number or shape of arguments, causing runtime TypeError or incorrect behavior.

🛠️ Suggested Fix:
Update all callers to match the new signature.
If the change is backward-incompatible, consider adding a compatibility shim:
def {func_name}(*args, **kwargs):
    # adapt old call shape to new signature
    ...

🔥 Risk Level: HIGH
"""
                    )

                else:
                    # Fallback: include the raw change text
                    formatted_changes.append(change)

            warning = "\n\n".join(formatted_changes)

            # Restore original file and cleanup backup
            shutil.copyfile(
                backup_path,
                resolved_full_path
            )

            os.remove(backup_path)

            return {
                "valid": False,
                "error": warning
            }
        # ---------------------------
        # Continue with existing flow
        # ---------------------------

        # --- LAYER 2: FAST COMPILATION CHECK (No Pytest, No Handoff Hangs) ---
        if file_path.endswith('.py'):
            # This directly compiles the bytecode, checking for indentation and deep syntax issues instantly
            import py_compile
            try:
                py_compile.compile(resolved_full_path, doraise=True)
                test_returncode = 0
                raw_test_failure_log = ""
            except py_compile.PyCompileError as compile_err:
                test_returncode = 1
                raw_test_failure_log = str(compile_err)
        else:
            # Fallback for other languages using simple syntax runners
            test_process = subprocess.run(
                ["node", "--check", resolved_full_path] if file_path.endswith(('.js', '.ts')) else ["npm", "test"],
                cwd=target_repo_dir,
                capture_output=True,
                text=True,
                timeout=5
            )
            test_returncode = test_process.returncode
            raw_test_failure_log = test_process.stdout or test_process.stderr

        # --- LAYER 3: ROUTE LOGICAL FAILURES TO AI ---
        if test_returncode != 0:
            analysis_prompt = f"""
You are a strict, elite IDE code linter and system architect.

FILE BEING FIXED:
{file_path}

SOURCE CODE INJECTED:
{proposed_content[:4000]}

COMPILER ERROR LOG:
{raw_test_failure_log}

Provide:
1. Root cause
2. Exact line causing issue
3. Corrected code
4. Short explanation
"""
            ai_explanation = generate_gemini_content(analysis_prompt)
            shutil.copyfile(backup_path, resolved_full_path)
            os.remove(backup_path)
            return {"valid": False, "error": ai_explanation}
            
        os.remove(backup_path)
        return {"valid": True, "error": None}
        
    except Exception as e:
        if os.path.exists(backup_path):
            shutil.copyfile(backup_path, resolved_full_path)
            os.remove(backup_path)
        return {"valid": False, "error": f"Staging Sandbox Exception: {str(e)}"}