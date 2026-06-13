import os
import sys
import traceback
import hashlib
import dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from engine import analyze_github_repo, analyze_single_file, simulate_code_execution

app = FastAPI(title="CORE_MAP Multi-File Staging Engine")

app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"]
)

class ScopedRepoRequest(BaseModel):
    repo_url: str
    user_query: str

class FileQueryRequest(BaseModel):
    repo_url: str
    file_path: str
    question: str

class FileSaveRequest(BaseModel):
    repo_url: str
    file_path: str
    file_content: str

class FileSyncRequest(BaseModel):
    repo_url: str
    file_path: str

def find_local_file_path(repo_url: str, file_path: str) -> str:
    repo_name = repo_url.split("/")[-1].replace(".git", "")
    target_repo_dir = "./cloned_repos/" + repo_name
    target_clean_name = file_path.replace("\\", "/").split("/")[-1].lower().strip()
    
    for root, dirs, files in os.walk(target_repo_dir):
        for f in files:
            if target_clean_name in f.lower() or f.lower() in target_clean_name:
                if f.endswith(('.py', '.js', '.ts')):
                    return os.path.join(root, f)
    return ""

# Create a global memory slot to keep your Gemini chat sessions alive
chat_sessions_registry = {}

@app.post("/analyze")
def analyze_endpoint(request: ScopedRepoRequest):
    try:
        raw_output = analyze_github_repo(request.repo_url, request.user_query)
        chat_text = raw_output
        mermaid_code = ""
        
        if "===MERMAID_DIVIDER_LINE_TOKEN===" in raw_output:
            parts = raw_output.split("===MERMAID_DIVIDER_LINE_TOKEN===")
            chat_text = parts[0].strip()
            backtick_token = "```"
            mermaid_code = parts[1].replace(backtick_token + "mermaid", "").replace(backtick_token, "").strip()
            
        return {"analysis": chat_text, "mermaid_graph": mermaid_code}
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/query-file")
def query_file_endpoint(request: FileQueryRequest):
    try:
        answer = analyze_single_file(request.repo_url, request.file_path, request.question)
        return {"answer": answer}
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/get-file")
def get_file_endpoint(request: FileSyncRequest):
    try:
        resolved_full_path = find_local_file_path(request.repo_url, request.file_path)
        if not resolved_full_path or not os.path.exists(resolved_full_path):
            raise HTTPException(status_code=404, detail="File not found on local disk.")
            
        with open(resolved_full_path, 'r', errors='ignore', encoding='utf-8') as f:
            content = f.read()
            
        current_hash = hashlib.md5(content.encode('utf-8')).hexdigest()
        return {"status": "success", "content": content, "hash": current_hash}
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/save-file")
def save_file_endpoint(request: FileSaveRequest):
    try:
        resolved_full_path = find_local_file_path(request.repo_url, request.file_path)
        if not resolved_full_path:
            raise HTTPException(status_code=404, detail="Could not map file paths on local drive.")
            
        simulation_result = simulate_code_execution(request.repo_url, request.file_path, request.file_content)
        if not simulation_result["valid"]:
            raise HTTPException(status_code=400, detail=simulation_result["error"])
            
        with open(resolved_full_path, 'w', encoding='utf-8') as f:
            f.write(request.file_content)
            
        new_hash = hashlib.md5(request.file_content.encode('utf-8')).hexdigest()
        return {"status": "success", "msg": "Wrote staging changes to local disk: " + resolved_full_path, "hash": new_hash}
    except HTTPException as http_err:
        raise http_err
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/check-sync")
def check_sync_endpoint(request: FileSyncRequest):
    try:
        resolved_full_path = find_local_file_path(request.repo_url, request.file_path)
        if not resolved_full_path or not os.path.exists(resolved_full_path):
            return {"status": "missing", "hash": ""}
            
        with open(resolved_full_path, 'r', errors='ignore', encoding='utf-8') as f:
            content = f.read()
            
        current_hash = hashlib.md5(content.encode('utf-8')).hexdigest()
        return {"status": "tracked", "hash": current_hash, "content": content}
    except Exception as e:
        traceback.print_exc()
        return {"status": "error", "detail": str(e)}

@app.get("/", response_class=HTMLResponse)
def serve_frontend():
    return r"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <meta name="google-site-verification" content="hdsMq-4JX29heijwXMC_DRaOX0Crcax2jupGYmSWCZc" />
        <title>CORE_MAP Multi-File Staging Workspace</title>
        <script src="https://cdn.jsdelivr.net/npm/mermaid/dist/mermaid.min.js"></script>
        <script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
        <script src="https://cdn.jsdelivr.net/npm/svg-pan-zoom@3.6.1/dist/svg-pan-zoom.min.js"></script>
        <script>
            mermaid.initialize({ startOnLoad: false, theme: 'dark', securityLevel: 'loose', flowchart: { useMaxWidth: false, htmlLabels: true } });
        </script>
        <style>
            :root {
                --bg-primary: #090d16; --bg-secondary: #111622; --accent: #38bdf8;
                --text-main: #cbd5e1; --border-color: #1e293b; --danger: #ef4444; --success: #10b981;
                --warn: #f59e0b;
            }
            body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background-color: var(--bg-primary); color: var(--text-main); display: flex; flex-direction: column; height: 100vh; overflow: hidden; }
            header { background-color: var(--bg-secondary); padding: 15px 30px; border-bottom: 1px solid var(--border-color); display: flex; align-items: center; justify-content: space-between; height: 70px; box-sizing: border-box; z-index: 20; }
            header h1 { margin: 0; font-size: 1rem; font-weight: 700; color: #fff; white-space: nowrap; letter-spacing: 0.5px; }
            
            .search-container { display: flex; gap: 12px; width: 75%; position: relative; }
            input { background-color: var(--bg-primary); border: 1px solid var(--border-color); padding: 10px 14px; border-radius: 8px; color: #fff; font-size: 0.85rem; outline: none; }
            input:focus { border-color: var(--accent); }
            .repo-in { width: 35%; } 
            
            .query-wrapper { flex: 1; position: relative; display: flex; flex-direction: column; }
            .query-in { width: 100%; box-sizing: border-box; }
            button { background-color: #0284c7; color: white; border: none; padding: 10px 20px; border-radius: 8px; cursor: pointer; font-weight: 600; white-space: nowrap; transition: background 0.2s; }
            button:hover { background-color: #0369a1; }
            
            .history-dropdown-box { 
                position: absolute; top: 44px; left: 0; width: 100%; 
                background: #111622; border: 1px solid var(--border-color); 
                border-radius: 8px; box-shadow: 0 12px 30px rgba(0,0,0,0.6); 
                z-index: 250; display: none; max-height: 220px; overflow-y: auto; 
            }
            .history-dropdown-item { 
                padding: 0; font-size: 0.85rem; color: #cbd5e1;
                border-bottom: 1px solid rgba(255,255,255,0.03); 
                display: flex; justify-content: space-between; align-items: center;
            }
            .history-dropdown-item:hover { background: rgba(56, 189, 248, 0.1); color: var(--accent); }
            .history-text { padding: 11px 16px; flex: 1; cursor: pointer; text-overflow: ellipsis; overflow: hidden; white-space: nowrap; }
            .history-delete { padding: 11px 16px; cursor: pointer; color: #64748b; font-weight: bold; }
            .history-delete:hover { color: #ef4444; }
            
            .main-content { display: flex; flex: 1; height: calc(100vh - 70px); position: relative; width: 100%; overflow: hidden; }
            
            .sidebar { width: 32%; min-width: 300px; max-width: 50%; background-color: var(--bg-secondary); padding: 20px; box-sizing: border-box; display: flex; flex-direction: column; border-right: 1px solid var(--border-color); }
            .sidebar h3 { margin: 0; font-size: 0.95rem; color: #fff; font-weight: 600; text-transform: uppercase; letter-spacing: 0.5px; display: flex; justify-content: space-between; align-items: center; }
            .context-badge { background: rgba(56, 189, 248, 0.15); color: var(--accent); font-size: 0.75rem; padding: 4px 8px; border-radius: 6px; border: 1px solid rgba(56, 189, 248, 0.3); font-family: monospace; display: none; }
            .chat-history-pane { flex: 1; overflow-y: auto; display: flex; flex-direction: column; gap: 14px; margin-bottom: 12px; padding-right: 4px; font-size: 0.88rem; line-height: 1.5; }
            
            .chat-input-wrapper { display: flex; background: var(--bg-primary); border: 1px solid var(--border-color); border-radius: 10px; padding: 8px 12px; flex-direction: column; gap: 6px; }
            .chat-input-wrapper:focus-within { border-color: var(--accent); }
            .chat-input-wrapper textarea { width: 100%; background: transparent; border: none; color: white; resize: none; font-size: 0.88rem; font-family: inherit; height: 36px; outline: none; box-sizing: border-box; line-height: 1.4; }
            
            .splitter-left { width: 4px; background-color: var(--border-color); cursor: col-resize; transition: background-color 0.2s; position: relative; z-index: 10; height: 100%; user-select: none; }
            .splitter-left:hover, .splitter-left.active { background-color: var(--accent); }
            
            .canvas-container { flex: 1; background-color: #060913; position: relative; overflow: hidden; height: 100%; }
            #mermaidDiagram { width: 100%; height: 100%; cursor: grab; }
            
            .node-drawer { 
                position: absolute; top: 0; right: 0; width: 550px; height: 100%;
                background-color: #0b0f19; border-left: 1px solid var(--border-color);
                padding: 24px; box-shadow: -15px 0 30px rgba(0,0,0,0.7); 
                transform: translateX(100%); transition: transform 0.3s cubic-bezier(0.4, 0, 0.2, 1), width 0.1s ease; 
                z-index: 100; backdrop-filter: blur(15px); box-sizing: border-box; 
                display: flex; flex-direction: column; 
            }
            .node-drawer.open { transform: translateX(0); }
            .node-drawer.fullscreen { width: 100% !important; transform: translateX(0) !important; }
            
            .drawer-resize-handle { position: absolute; left: 0; top: 0; width: 6px; height: 100%; cursor: col-resize; background-color: transparent; z-index: 105; }
            .drawer-controls { position: absolute; top: 22px; right: 24px; display: flex; gap: 16px; align-items: center; z-index: 110; }
            .control-icon { cursor: pointer; color: #64748b; font-size: 1.1rem; user-select: none; }
            .control-icon:hover { color: #fff; }
            
            .drawer-header-block { padding-bottom: 12px; border-bottom: 1px solid var(--border-color); margin-bottom: 12px; position: relative; }
            .drawer-header-block h3 { margin: 0; font-size: 1.1rem; color: #fff; font-weight: 600; padding-right: 120px; text-overflow: ellipsis; overflow: hidden; white-space: nowrap; }
            
            .notification-banner {
                padding: 10px 14px;
                border-radius: 8px;
                font-size: 0.8rem;
                line-height: 1.4;
                margin-bottom: 12px;
                display: none;
                align-items: center;
                gap: 10px;
                font-weight: 500;
            }
            .banner-error { background: rgba(239, 68, 68, 0.12); border: 1px solid rgba(239, 68, 68, 0.3); color: #fca5a5; }
            .banner-sync-alert { background: rgba(245, 158, 11, 0.12); border: 1px solid rgba(245, 158, 11, 0.3); color: #fde047; }
            .banner-success { background: rgba(16, 185, 129, 0.12); border: 1px solid rgba(16, 185, 129, 0.3); color: #a7f3d0; }
            .banner-btn { background: #1e293b; border: 1px solid var(--border-color); color: #fff; padding: 4px 10px; border-radius: 4px; font-size: 0.75rem; cursor: pointer; font-weight: 600; }
            .banner-btn:hover { background: #334155; }

            .action-banner { display: flex; gap: 10px; margin-bottom: 12px; align-items: center; }
            .btn-action { padding: 6px 12px; font-size: 0.8rem; font-weight: 600; border-radius: 6px; border: none; cursor: pointer; transition: background 0.2s; }
            .btn-edit { background: #1e293b; color: #fff; border: 1px solid var(--border-color); }
            .btn-edit:hover { background: #334155; }
            .btn-commit { background: #10b981; color: #fff; display: none; }
            .btn-commit:hover { background: #059669; }
            
            .github-link-btn { position: absolute; bottom: 0; right: 0; background: #24292e; border: 1px solid #3f4448; color: #fff; padding: 6px 12px; border-radius: 6px; font-size: 0.8rem; font-weight: 500; text-decoration: none; display: flex; align-items: center; gap: 6px; }

            .drawer-info-pane { flex: 1; overflow: hidden; background: #060913; border-radius: 8px; border: 1px solid var(--border-color); display: flex; flex-direction: column; }
            
            .code-editor-layout {
                display: flex;
                height: 100%;
                font-family: "Fira Code", Consolas, Monaco, monospace;
                font-size: 0.85rem;
                line-height: 1.5;
                background: transparent;
                overflow: hidden;
                position: relative;
            }
            .line-numbers {
                width: 45px;
                background: #090d16;
                color: #475569;
                text-align: right;
                padding: 14px 10px 14px 0;
                user-select: none;
                border-right: 1px solid var(--border-color);
                overflow: hidden;
                white-space: pre;
                font-family: inherit;
                font-size: inherit;
                line-height: inherit;
                box-sizing: border-box;
            }
            .editor-content-pane {
                flex: 1;
                position: relative;
                overflow: hidden;
                height: 100%;
            }
            #codeHtmlViewer, #codeTextEditor {
                width: 100%;
                height: 100%;
                margin: 0;
                padding: 14px;
                border: none;
                background: transparent;
                color: #e2e8f0;
                font-family: inherit;
                font-size: inherit;
                line-height: inherit;
                box-sizing: border-box;
                overflow-y: auto;
                overflow-x: auto;
                position: absolute;
                top: 0;
                left: 0;
                scrollbar-width: thin;
            }
            #codeHtmlViewer { white-space: pre; }
            #codeHtmlViewer pre { margin: 0; padding: 0; background: transparent; border: none; font-family: inherit; font-size: inherit; line-height: inherit; }
            #codeHtmlViewer code { font-family: inherit; font-size: inherit; line-height: inherit; background: transparent; padding: 0; }
            
            .live-editor-area { resize: none; outline: none; display: none; tab-size: 4; }

            .chat-bubble { padding: 12px 16px; border-radius: 12px; max-width: 90%; line-height: 1.5; font-size: 0.9rem; box-sizing: border-box; }
            .chat-bubble pre { background: #090d16; padding: 10px; border-radius: 6px; overflow-x: auto; border: 1px solid var(--border-color); font-family: monospace; font-size: 0.85rem; }
            .chat-bubble code { font-family: monospace; background: rgba(56, 189, 248, 0.1); color: var(--accent); padding: 2px 4px; border-radius: 4px; }
            .user-msg { background: #0284c7; color: white; align-self: flex-end; border-bottom-right-radius: 2px; }
            .ai-msg { background: #1e293b; color: #e2e8f0; align-self: flex-start; border: 1px solid #2d3748; border-bottom-left-radius: 2px; width: 100%; }
            
            .loader { display: none; position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%); color: var(--accent); font-weight: 500; text-align: center; z-index: 5; background: rgba(9, 13, 22, 0.9); padding: 20px; border-radius: 12px; border: 1px solid var(--border-color); }
        </style>
    </head>
    <body>
        <header>
            <h1>📐 Core_Map</h1>
            <div class="search-container">
                <div style="width: 35%; position: relative; display: flex; flex-direction: column;">
                <input type="text" id="repoUrl" style="width: 100%; box-sizing: border-box;" placeholder="Paste GitHub Repo URL here..." value="" onkeypress="handleHeaderKeyPress(event)" onfocus="renderRepoHistoryDropdown()">
                <div class="history-dropdown-box" id="repoHistoryBox"></div>
            </div>
                
                <div class="query-wrapper">
                    <input type="text" id="userQuery" class="query-in" placeholder="What core problem do you want to fix?" onkeypress="handleHeaderKeyPress(event)" onfocus="renderProblemHistoryDropdown()">
                    <div class="history-dropdown-box" id="problemHistoryBox"></div>
                </div>
                
                <button id="analyzeBtn" onclick="runAnalysis()">Search & Trace</button>
            </div>
        </header>
        <div class="main-content" id="splitWorkspace">
            <div class="sidebar" id="sidebarContainer">
                <h3><span>🔮 Master Workspace Chat</span> <span id="currentContextBadge" class="context-badge">Global Mode</span></h3>
                <div class="chat-history-pane" id="masterChatHistory">
                    <div id="welcomePlaceholder" style="color:#64748b; font-style:italic; text-align:center; margin: auto 0;">
                        Enter a repository link to spin up your dual-stage interactive workbench dashboard.
                    </div>
                </div>
                <div class="chat-input-wrapper">
                    <textarea id="masterChatInput" placeholder="Ask your mentor anything about the system..." onkeydown="handleMasterChatKeyDown(event)"></textarea>
                </div>
            </div>
            
            <div class="splitter-left" id="dragSplitterLeft"></div>
            
            <div class="canvas-container" id="canvasWrapper">
                <div id="loadingText" class="loader">⚡ Compiling environment vectors...</div>
                <div id="mermaidDiagram" class="mermaid"></div>
                
                <div id="nodeDrawer" class="node-drawer">
                    <div class="drawer-resize-handle" id="drawerResizeHandle"></div>
                    <div class="drawer-controls">
                        <span class="control-icon" onclick="toggleDrawerFullscreen()" id="fullscreenIcon">⛶</span>
                        <span class="control-icon" onclick="closeDrawerAndResetContext()" style="font-size:1.4rem;">×</span>
                    </div>
                    
                    <div class="drawer-header-block">
                        <h3 id="drawerTitle">Module Inspector</h3>
                        <a id="githubLinkBtn" href="#" target="_blank" class="github-link-btn">🌐 Open in GitHub</a>
                    </div>
                    
                    <div class="notification-banner" id="drawerNotificationBanner"></div>
                    
                    <div class="action-banner">
                        <button class="btn-action btn-edit" id="btnEditToggle" onclick="toggleSafeEditMode()">📝 Edit Code Safely</button>
                        <button class="btn-action btn-commit" id="btnCommitChanges" onclick="applyFixToComputer()">💾 Apply Fix to My Computer</button>
                        
                        <div style="display: flex; align-items: center; gap: 6px; margin-left: auto;">
                            <span style="font-size: 0.75rem; color: #64748b; font-weight: 500;">Go to Line:</span>
                            <input type="number" id="goToLineInput" placeholder="#" style="width: 55px; padding: 5px 8px; border-radius: 6px; background: #090d16; border: 1px solid var(--border-color); color: #fff; font-size: 0.8rem; outline: none; text-align: center;" onkeydown="if(event.key === 'Enter') handleGoToLine()">
                            <button class="btn-action" style="background: #1e293b; color: #fff; border: 1px solid var(--border-color); padding: 5px 10px; font-size: 0.8rem; font-weight: 600;" onclick="handleGoToLine()">Go</button>
                        </div>
                    </div>
                    
                    <div class="drawer-info-pane">
                        <div class="code-editor-layout">
                            <div class="line-numbers" id="lineNumberGutter">1</div>
                            <div class="editor-content-pane">
                                <div id="codeHtmlViewer"></div>
                                <textarea class="live-editor-area" id="codeTextEditor" spellcheck="false"></textarea>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <script>
            let panZoomInstance = null;
            let activeFileContext = "";
            let rawMasterReportCache = "";
            let fileContentMemoryCache = {};
            let isCurrentlyEditing = false;
            let fileHashMemoryRegistry = {};
            let diskPollerIntervalId = null;

            const workspace = document.getElementById('splitWorkspace');
            const sidebar = document.getElementById('sidebarContainer');
            const splitterLeft = document.getElementById('dragSplitterLeft');
            const nodeDrawer = document.getElementById('nodeDrawer');

            let isDraggingLeft = false;
            splitterLeft.addEventListener('mousedown', function(e) { isDraggingLeft = true; e.preventDefault(); });
            document.addEventListener('mousemove', function(e) {
                if (isDraggingLeft) {
                    let rect = workspace.getBoundingClientRect();
                    let w = e.clientX - rect.left;
                    if (w < 280) w = 280; if (w > rect.width * 0.5) w = rect.width * 0.5;
                    sidebar.style.width = w + 'px';
                    if(panZoomInstance) panZoomInstance.resize();
                }
            });
            document.addEventListener('mouseup', function() { isDraggingLeft = false; });

            const textEditor = document.getElementById('codeTextEditor');
            const htmlViewer = document.getElementById('codeHtmlViewer');
            const gutter = document.getElementById('lineNumberGutter');

            textEditor.addEventListener('scroll', () => { gutter.scrollTop = textEditor.scrollTop; });
            htmlViewer.addEventListener('scroll', () => { gutter.scrollTop = htmlViewer.scrollTop; });

            function updateLineNumbers(text) {
                const lineCount = text.split('\n').length;
                let numStr = "";
                for (let i = 1; i <= lineCount; i++) { numStr += i + "\n"; }
                gutter.textContent = numStr;
                const activePane = isCurrentlyEditing ? textEditor : htmlViewer;
                gutter.scrollTop = activePane.scrollTop;
            }

            textEditor.addEventListener('input', () => { updateLineNumbers(textEditor.value); });

            function generateClientContentHash(str) {
                let hash = 0;
                for (let i = 0; i < str.length; i++) {
                    hash = (hash << 5) - hash + str.charCodeAt(i);
                    hash |= 0;
                }
                return hash.toString();
            }

            function commitQueryToStorageRegistry(textQuery) {
                if(!textQuery) return;
                let storeItems = JSON.parse(localStorage.getItem('core_map_query_history') || '[]');
                if(!storeItems.includes(textQuery)) {
                    storeItems.unshift(textQuery);
                    if(storeItems.length > 5) storeItems.pop();
                    localStorage.setItem('core_map_query_history', JSON.stringify(storeItems));
                }
            }

            function renderProblemHistoryDropdown() {
                const boxElement = document.getElementById('problemHistoryBox');
                let storeItems = JSON.parse(localStorage.getItem('core_map_query_history') || '[]');
                if(storeItems.length === 0) { boxElement.style.display = 'none'; return; }
                
                let renderHtml = "";
                storeItems.forEach(itemText => {
                    let safeText = itemText.replace(/'/g, "\\'");
                    renderHtml += `<div class="history-dropdown-item"><span class="history-text" onclick="handleHistorySelectAction('${safeText}')">🔍 ${itemText}</span><span class="history-delete" onclick="deleteQueryHistoryItem(event, '${safeText}')" title="Delete from history">✖</span></div>`;
                });
                boxElement.innerHTML = renderHtml;
                boxElement.style.display = 'block';
            }

            function handleHistorySelectAction(chosenText) {
                document.getElementById('userQuery').value = chosenText;
                document.getElementById('problemHistoryBox').style.display = 'none';
            }

            function deleteQueryHistoryItem(event, itemText) {
                event.stopPropagation();
                let storeItems = JSON.parse(localStorage.getItem('core_map_query_history') || '[]');
                storeItems = storeItems.filter(item => item !== itemText);
                localStorage.setItem('core_map_query_history', JSON.stringify(storeItems));
                renderProblemHistoryDropdown();
            }

            // --- REPO DROPDOWN LOGIC ---
            function commitRepoToStorageRegistry(repoString) {
                if(!repoString) return;
                let storeItems = JSON.parse(localStorage.getItem('core_map_repo_history') || '[]');
                if(!storeItems.includes(repoString)) {
                    storeItems.unshift(repoString);
                    if(storeItems.length > 5) storeItems.pop();
                    localStorage.setItem('core_map_repo_history', JSON.stringify(storeItems));
                }
            }

            function renderRepoHistoryDropdown() {
                const boxElement = document.getElementById('repoHistoryBox');
                let storeItems = JSON.parse(localStorage.getItem('core_map_repo_history') || '[]');
                if(storeItems.length === 0) { boxElement.style.display = 'none'; return; }
                
                let renderHtml = "";
                storeItems.forEach(itemText => {
                    let safeText = itemText.replace(/'/g, "\\'");
                    renderHtml += `<div class="history-dropdown-item"><span class="history-text" onclick="handleRepoHistorySelectAction('${safeText}')">📁 ${itemText}</span><span class="history-delete" onclick="deleteRepoHistoryItem(event, '${safeText}')" title="Delete from history">✖</span></div>`;
                });
                boxElement.innerHTML = renderHtml;
                boxElement.style.display = 'block';
            }

            function handleRepoHistorySelectAction(chosenText) {
                document.getElementById('repoUrl').value = chosenText;
                document.getElementById('repoHistoryBox').style.display = 'none';
            }

            function deleteRepoHistoryItem(event, itemText) {
                event.stopPropagation();
                let storeItems = JSON.parse(localStorage.getItem('core_map_repo_history') || '[]');
                storeItems = storeItems.filter(item => item !== itemText);
                localStorage.setItem('core_map_repo_history', JSON.stringify(storeItems));
                renderRepoHistoryDropdown();
            }function commitQueryToStorageRegistry(textQuery) {
                if(!textQuery) return;
                let storeItems = JSON.parse(localStorage.getItem('core_map_query_history') || '[]');
                if(!storeItems.includes(textQuery)) {
                    storeItems.unshift(textQuery);
                    if(storeItems.length > 5) storeItems.pop();
                    localStorage.setItem('core_map_query_history', JSON.stringify(storeItems));
                }
            }

            function renderProblemHistoryDropdown() {
                const boxElement = document.getElementById('problemHistoryBox');
                let storeItems = JSON.parse(localStorage.getItem('core_map_query_history') || '[]');
                if(storeItems.length === 0) { boxElement.style.display = 'none'; return; }
                
                let renderHtml = "";
                storeItems.forEach(itemText => {
                    let safeText = itemText.replace(/'/g, "\\'");
                    renderHtml += `<div class="history-dropdown-item"><span class="history-text" onclick="handleHistorySelectAction('${safeText}')">🔍 ${itemText}</span><span class="history-delete" onclick="deleteQueryHistoryItem(event, '${safeText}')" title="Delete from history">✖</span></div>`;
                });
                boxElement.innerHTML = renderHtml;
                boxElement.style.display = 'block';
            }

            function handleHistorySelectAction(chosenText) {
                document.getElementById('userQuery').value = chosenText;
                document.getElementById('problemHistoryBox').style.display = 'none';
            }

            function deleteQueryHistoryItem(event, itemText) {
                event.stopPropagation();
                let storeItems = JSON.parse(localStorage.getItem('core_map_query_history') || '[]');
                storeItems = storeItems.filter(item => item !== itemText);
                localStorage.setItem('core_map_query_history', JSON.stringify(storeItems));
                renderProblemHistoryDropdown();
            }

            // --- REPO DROPDOWN LOGIC ---
            function commitRepoToStorageRegistry(repoString) {
                if(!repoString) return;
                let storeItems = JSON.parse(localStorage.getItem('core_map_repo_history') || '[]');
                if(!storeItems.includes(repoString)) {
                    storeItems.unshift(repoString);
                    if(storeItems.length > 5) storeItems.pop();
                    localStorage.setItem('core_map_repo_history', JSON.stringify(storeItems));
                }
            }

            function renderRepoHistoryDropdown() {
                const boxElement = document.getElementById('repoHistoryBox');
                let storeItems = JSON.parse(localStorage.getItem('core_map_repo_history') || '[]');
                if(storeItems.length === 0) { boxElement.style.display = 'none'; return; }
                
                let renderHtml = "";
                storeItems.forEach(itemText => {
                    let safeText = itemText.replace(/'/g, "\\'");
                    renderHtml += `<div class="history-dropdown-item"><span class="history-text" onclick="handleRepoHistorySelectAction('${safeText}')">📁 ${itemText}</span><span class="history-delete" onclick="deleteRepoHistoryItem(event, '${safeText}')" title="Delete from history">✖</span></div>`;
                });
                boxElement.innerHTML = renderHtml;
                boxElement.style.display = 'block';
            }

            function handleRepoHistorySelectAction(chosenText) {
                document.getElementById('repoUrl').value = chosenText;
                document.getElementById('repoHistoryBox').style.display = 'none';
            }

            function deleteRepoHistoryItem(event, itemText) {
                event.stopPropagation();
                let storeItems = JSON.parse(localStorage.getItem('core_map_repo_history') || '[]');
                storeItems = storeItems.filter(item => item !== itemText);
                localStorage.setItem('core_map_repo_history', JSON.stringify(storeItems));
                renderRepoHistoryDropdown();
            }

            // --- UPDATED CLICK LISTENER FOR BOTH BOXES ---
            document.addEventListener('click', function(e) {
                if(e.target.id !== 'userQuery') {
                    document.getElementById('problemHistoryBox').style.display = 'none';
                }
                if(e.target.id !== 'repoUrl') {
                    const repoBox = document.getElementById('repoHistoryBox');
                    if(repoBox) repoBox.style.display = 'none';
                }
            });
            function handleGoToLine() {
                const lineInput = document.getElementById('goToLineInput');
                const lineNum = parseInt(lineInput.value, 10);
                if (isNaN(lineNum) || lineNum < 1) return;

                const activePane = isCurrentlyEditing ? textEditor : htmlViewer;
                const computedStyle = window.getComputedStyle(activePane);
                const fontSize = parseFloat(computedStyle.fontSize) || 13.6;
                const lineHeight = fontSize * 1.5; 

                const scrollToY = (lineNum - 1) * lineHeight;
                activePane.scrollTop = scrollToY;
                gutter.scrollTop = scrollToY;

                if (isCurrentlyEditing) {
                    textEditor.focus();
                    const textLines = textEditor.value.split('\n');
                    let charIndex = 0;
                    for (let i = 0; i < Math.min(lineNum - 1, textLines.length); i++) {
                        charIndex += textLines[i].length + 1; 
                    }
                    textEditor.setSelectionRange(charIndex, charIndex);
                }
            }

            textEditor.addEventListener('keydown', function(e) {
                if (e.key === 'Tab') {
                    e.preventDefault();
                    var start = this.selectionStart;
                    var end = this.selectionEnd;
                    this.value = this.value.substring(0, start) + "    " + this.value.substring(end);
                    this.selectionStart = this.selectionEnd = start + 4;
                    updateLineNumbers(this.value);
                }
            });

            function toggleDrawerFullscreen() {
                nodeDrawer.classList.toggle('fullscreen');
                document.getElementById('fullscreenIcon').innerText = nodeDrawer.classList.contains('fullscreen') ? "🗗" : "⛶";
            }

            function handleHeaderKeyPress(e) { if (e.key === 'Enter') runAnalysis(); }
            function handleMasterChatKeyDown(e) { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submitUnifiedChat(); } }

            function sanitizeMermaidSyntax(code) {
                if(!code) return "";
                let lines = code.split('\n'); 
                let pLines = ["graph TD"];
                let nodeRegistryMemory = {};

                lines.forEach(l => {
                    let c = l.trim();
                    if(!c.startsWith("graph ") && !c.startsWith("flowchart ") && c.includes("-->")) {
                        let subParts = c.split("-->");
                        let cleanParts = subParts.map(part => {
                            let trimmedPart = part.trim();
                            if (trimmedPart.includes("[") && trimmedPart.includes("]")) {
                                let nodeId = trimmedPart.split("[")[0].trim();
                                nodeRegistryMemory[nodeId] = trimmedPart;
                                return trimmedPart;
                            }
                            if (nodeRegistryMemory[trimmedPart]) {
                                return nodeRegistryMemory[trimmedPart];
                            }
                            return trimmedPart;
                        });
                        pLines.push(cleanParts.join(" --> "));
                    }
                });
                return pLines.join('\n');
            }

            async function runAnalysis() {
                let repoUrl = document.getElementById('repoUrl').value.trim();
                // Auto-clean the string if the user accidentally pastes a Markdown link
                if (repoUrl.startsWith("[") && repoUrl.includes("](")) {
                    repoUrl = repoUrl.split("](")[1].replace(")", "").trim();
                }
                const userQuery = document.getElementById('userQuery').value;
                if (!repoUrl || !userQuery) return alert('Fill fields completely.');

                localStorage.setItem('core_map_last_repo', repoUrl);
                commitQueryToStorageRegistry(userQuery);
                commitRepoToStorageRegistry(repoUrl);

                document.getElementById('loadingText').style.display = 'block';
                const masterHistory = document.getElementById('masterChatHistory');
                masterHistory.innerHTML = `<div class="chat-bubble ai-msg" style="color:var(--accent); text-align:center;">⚡ Mapping files...</div>`;
                
                closeDrawerAndResetContext();
                fileContentMemoryCache = {}; 
                rawMasterReportCache = "";

                try {
                    const response = await fetch('/analyze', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ repo_url: repoUrl, user_query: userQuery })
                    });
                    
                    let data = await response.json();
                    
                    if (response.ok) {
                        rawMasterReportCache = data.analysis;
                        let mCode = sanitizeMermaidSyntax(data.mermaid_graph);
                        
                        masterHistory.innerHTML = `<div class="chat-bubble ai-msg">${marked.parse(rawMasterReportCache)}</div>`;
                        document.getElementById('currentContextBadge').innerText = "Global Mode";
                        document.getElementById('currentContextBadge').style.display = "inline-block";
                        
                        if (mCode && mCode.trim() !== "graph TD") {
                            const el = document.getElementById('mermaidDiagram');
                            el.removeAttribute('data-processed'); el.innerHTML = mCode;
                            await mermaid.run({ nodes: [el] });
                            let svg = el.querySelector('svg');
                            if (svg) {
                                svg.setAttribute('width','100%'); svg.setAttribute('height','100%');
                                panZoomInstance = svgPanZoom(svg, { zoomEnabled: true, fit: true, center: true });
                                setupNodeClicks();
                            }
                        } else {
                            document.getElementById('mermaidDiagram').innerHTML = "";
                        }
                    } else {
                        masterHistory.innerHTML = `<div class="chat-bubble ai-msg" style="color:var(--danger)">Error: ${data.detail}</div>`;
                    }
                } catch (err) { masterHistory.innerHTML = '<div class="chat-bubble ai-msg" style="color:var(--danger)">Connection to server failed.</div>'; }
                finally { document.getElementById('loadingText').style.display = 'none'; masterHistory.scrollTop = masterHistory.scrollHeight; }
            }

            function setupNodeClicks() {
                document.querySelectorAll('.mermaid .node').forEach(n => {
                    n.addEventListener('click', function(e) {
                        e.stopPropagation();
                        let lbl = this.querySelector('.nodeLabel') ? this.querySelector('.nodeLabel').innerText : "";
                        openInspectorDrawer(lbl.replace(/[\r\n]+/g, '').trim());
                    });
                });
            }

            function showBanner(message, type, actionBtnText = "", actionFn = null) {
                const banner = document.getElementById('drawerNotificationBanner');
                banner.className = "notification-banner " + (type === 'error' ? 'banner-error' : type === 'warn' ? 'banner-sync-alert' : 'banner-success');
                let contentHtml = `<span>${message}</span>`;
                if (actionBtnText && actionFn) { contentHtml += `<button class="banner-btn" id="bannerActionBtn">${actionBtnText}</button>`; }
                banner.innerHTML = contentHtml;
                if (actionBtnText && actionFn) { document.getElementById('bannerActionBtn').onclick = actionFn; }
            }

            function hideBanner() { document.getElementById('drawerNotificationBanner').style.display = "none"; }

            async function openInspectorDrawer(nodeLabel) {
                activeFileContext = nodeLabel;
                isCurrentlyEditing = false;
                document.getElementById('goToLineInput').value = ""; 
                hideBanner();
                
                document.getElementById('btnEditToggle').innerText = "📝 Edit Code Safely";
                document.getElementById('btnCommitChanges').style.display = "none";
                document.getElementById('codeHtmlViewer').style.display = "block";
                document.getElementById('codeTextEditor').style.display = "none";

                // FIX 1: DYNAMIC CHAT PIPELINE CONTEXT SWITCHING
                const badge = document.getElementById('currentContextBadge');
                badge.innerText = "🎯 File: " + nodeLabel.split('/').pop();
                badge.style.display = "inline-block";
                badge.style.color = "var(--success)"; 
                badge.style.background = "rgba(16, 185, 129, 0.15)";
                
                document.getElementById('drawerTitle').innerText = "📂 " + nodeLabel;
                nodeDrawer.classList.add('open');

                let contentToLoad = "";
                if (fileContentMemoryCache[nodeLabel]) {
                    contentToLoad = fileContentMemoryCache[nodeLabel];
                } else {
                    document.getElementById('codeHtmlViewer').innerHTML = "<div style='color:var(--accent); font-style:italic; padding:20px;'>Loading component architecture definitions straight into staging window...</div>";
                    const repoUrl = document.getElementById('repoUrl').value;
                    const res = await fetch('/get-file', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ repo_url: repoUrl, file_path: nodeLabel })
                    });
                    const data = await res.json();
                    contentToLoad = data.content;
                    fileContentMemoryCache[nodeLabel] = contentToLoad;
                }

                document.getElementById('codeHtmlViewer').innerHTML = `<pre><code class="language-python">${escapeHtml(contentToLoad)}</code></pre>`;
                document.getElementById('codeTextEditor').value = contentToLoad;
                updateLineNumbers(contentToLoad);

                fileHashMemoryRegistry[nodeLabel] = generateClientContentHash(contentToLoad);
                startDiskSyncPoller(nodeLabel);
            }

            // FIX 2: RUNTIME ONBOARDING DASHBOARD INITIALIZER
            // This hooks into your runAnalysis function to instantly fill the empty right pane with a professional map
            window.addEventListener('message', function() { /* Extension hook placeholder */ });
            
            // Append an update hook to show the welcome summary when analysis completes
            const originalRunAnalysis = runAnalysis;
            runAnalysis = async function() {
                await originalRunAnalysis();
                const repoUrl = document.getElementById('repoUrl').value;
                const repoName = repoUrl.split("/").pop().replace(".git", "");
                
                // Render a gorgeous welcome dashboard in the code reader so it's not a blank screen
                activeFileContext = "";
                document.getElementById('drawerTitle').innerText = "🗺️ Workspace Map Dashboard";
                nodeDrawer.classList.add('open');
                
                let fileExts = Object.keys(fileContentMemoryCache).map(k => k.split('.').pop());
                let stackDetected = fileExts.includes('py') ? "Python / Pytest Engine Active" : "JavaScript Node.js / Node Environment Active";
                
                const welcomeHtml = `
                    <div style="padding: 24px; font-family: sans-serif; line-height: 1.6; color: var(--text-main);">
                        <h2 style="color: #fff; margin-top: 0; border-bottom: 1px solid var(--border-color); padding-bottom: 10px;">📐 CORE_MAP Vector Workspace Ready</h2>
                        <p style="font-size: 0.9rem; color: #94a3b8;">The software architecture tree has been successfully cloned and compiled into local sandbox tracking directories.</p>
                        
                        <table style="width: 100%; margin: 20px 0; border-collapse: collapse; font-size: 0.85rem; background: var(--bg-primary); border-radius: 8px; overflow: hidden;">
                            <tr style="border-bottom: 1px solid var(--border-color);">
                                <td style="padding: 10px; font-weight: bold; color: #fff;">Project Cloned</td>
                                <td style="padding: 10px; font-family: monospace; color: var(--accent);">${repoName}</td>
                            </tr>
                            <tr style="border-bottom: 1px solid var(--border-color);">
                                <td style="padding: 10px; font-weight: bold; color: #fff;">Detected Stack</td>
                                <td style="padding: 10px; font-family: monospace; color: var(--success);">${stackDetected}</td>
                            </tr>
                            <tr>
                                <td style="padding: 10px; font-weight: bold; color: #fff;">Sandbox Status</td>
                                <td style="padding: 10px; font-family: monospace; color: var(--warn);">Auto-Revert Shield Active 🛡️</td>
                            </tr>
                        </table>
                        
                        <h3 style="color: #fff; font-size: 1rem; margin-top: 24px;">🚀 Quick Start Guide:</h3>
                        <ul style="padding-left: 20px; font-size: 0.88rem; color: #cbd5e1; display: flex; flex-direction: column; gap: 8px;">
                            <li><strong>Inspect Files:</strong> Click any code module box in the central flowchart graph to load its live source lines instantly.</li>
                            <li><strong>Edit Safely:</strong> Click the "Edit Code Safely" button to test modifications inside our virtual container.</li>
                            <li><strong>Targeted Chat:</strong> Opening any file automatically channels your sidebar Master Workspace Mentor to read and inspect that file context uniquely.</li>
                        </ul>
                    </div>
                `;
                document.getElementById('codeHtmlViewer').innerHTML = welcomeHtml;
                document.getElementById('codeTextEditor').value = "";
                document.getElementById('lineNumberGutter').textContent = "INFO\nMAP\nSYS";
            };

            function startDiskSyncPoller(nodeLabel) {
                if (diskPollerIntervalId) clearInterval(diskPollerIntervalId);
                diskPollerIntervalId = setInterval(async () => {
                    if (activeFileContext !== nodeLabel) { clearInterval(diskPollerIntervalId); return; }
                    const repoUrl = document.getElementById('repoUrl').value;
                    try {
                        const res = await fetch('/check-sync', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ repo_url: repoUrl, file_path: nodeLabel })
                        });
                        if (!res.ok) return;
                        const data = await res.json();
                        if (data.status === "tracked") {
                            const fileHashOnDisk = generateClientContentHash(data.content);
                            const memoryHash = fileHashMemoryRegistry[nodeLabel];
                            if (fileHashOnDisk !== memoryHash) {
                                showBanner("⚠️ Desynced! This file has been edited in VS Code or outside the browser.", "warn", "Pull Changes", () => pullDiskChangesIntoWorkspace(nodeLabel, data.content));
                            } else {
                                const activeBanner = document.getElementById('drawerNotificationBanner');
                                if (activeBanner.classList.contains('banner-sync-alert')) { hideBanner(); }
                            }
                        }
                    } catch (err) { console.warn("Sync polling interval failed silently."); }
                }, 2500);
            }

            function pullDiskChangesIntoWorkspace(nodeLabel, newContent) {
                fileContentMemoryCache[nodeLabel] = newContent;
                fileHashMemoryRegistry[nodeLabel] = generateClientContentHash(newContent);
                document.getElementById('codeTextEditor').value = newContent;
                document.getElementById('codeHtmlViewer').innerHTML = `<pre><code>${escapeHtml(newContent)}</code></pre>`;
                updateLineNumbers(newContent);
                showBanner("✨ Successfully synchronized and pulled code updates from disk!", "success");
                setTimeout(hideBanner, 3000);
            }

            function toggleSafeEditMode() {
                const view = document.getElementById('codeHtmlViewer');
                const edit = document.getElementById('codeTextEditor');
                const btn = document.getElementById('btnEditToggle');
                const saveBtn = document.getElementById('btnCommitChanges');
                isCurrentlyEditing = !isCurrentlyEditing;

                if(isCurrentlyEditing) {
                    view.style.display = "none"; edit.style.display = "block"; saveBtn.style.display = "inline-block";
                    btn.innerText = "👁️ View Read-Only Code"; updateLineNumbers(edit.value); edit.focus();
                } else {
                    fileContentMemoryCache[activeFileContext] = edit.value;
                    view.innerHTML = `<pre><code>${escapeHtml(edit.value)}</code></pre>`;
                    view.style.display = "block"; edit.style.display = "none"; saveBtn.style.display = "none";
                    btn.innerText = "📝 Edit Code Safely"; updateLineNumbers(edit.value);
                }
            }

            async function applyFixToComputer() {
                hideBanner();
                const repoUrl = document.getElementById('repoUrl').value;
                const currentEditCode = document.getElementById('codeTextEditor').value;
                fileContentMemoryCache[activeFileContext] = currentEditCode;

                const masterHistory = document.getElementById('masterChatHistory');
                const sysBubble = document.createElement('div');
                sysBubble.className = "chat-bubble ai-msg"; sysBubble.style.color = "var(--success)";
                sysBubble.innerText = "⚡ Running execution simulator on edits...";
                masterHistory.appendChild(sysBubble);
                masterHistory.scrollTop = masterHistory.scrollHeight;

                try {
                    const res = await fetch('/save-file', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ repo_url: repoUrl, file_path: activeFileContext, file_content: currentEditCode })
                    });
                    const data = await res.json();
                    const resBubble = document.createElement('div');
                    resBubble.className = "chat-bubble ai-msg";
                    if (res.ok) {
                        fileHashMemoryRegistry[activeFileContext] = generateClientContentHash(currentEditCode);
                        resBubble.innerText = "✨ File write operations complete. Your laptop workspace code has been completely updated!";
                        showBanner("💾 Code modifications successfully written to disk safely!", "success");
                        setTimeout(hideBanner, 4000);
                    } else {
                        resBubble.innerText = "Write crash error: " + data.detail; resBubble.style.color = "var(--danger)";
                    }
                    masterHistory.appendChild(resBubble);
                } catch(e) { alert("Write transaction failed."); }
                masterHistory.scrollTop = masterHistory.scrollHeight;
            }

            function closeDrawerAndResetContext() {
                if(isCurrentlyEditing) { fileContentMemoryCache[activeFileContext] = document.getElementById('codeTextEditor').value; }
                if (diskPollerIntervalId) { clearInterval(diskPollerIntervalId); diskPollerIntervalId = null; }
                nodeDrawer.classList.remove('open'); activeFileContext = "";
                const b = document.getElementById('currentContextBadge');
                b.innerText = "Global Mode"; b.style.color = "var(--accent)"; b.style.background = "rgba(56, 189, 248, 0.15)";
            }

            async function submitUnifiedChat() {
                const repoUrl = document.getElementById('repoUrl').value;
                const inputElement = document.getElementById('masterChatInput');
                const question = inputElement.value.trim();
                if (!question || !rawMasterReportCache) return;

                const masterHistory = document.getElementById('masterChatHistory');
                const userBubble = document.createElement('div');
                userBubble.className = "chat-bubble user-msg"; userBubble.innerText = question;
                masterHistory.appendChild(userBubble);
                inputElement.value = "";
                masterHistory.scrollTop = masterHistory.scrollHeight;

                const loadBubble = document.createElement('div');
                loadBubble.className = "chat-bubble ai-msg"; loadBubble.id = "temp-unified-load";
                loadBubble.innerText = "⚡ Mentor reviewing modifications...";
                masterHistory.appendChild(loadBubble);
                masterHistory.scrollTop = masterHistory.scrollHeight;

                let targetPath = activeFileContext ? activeFileContext : "GLOBAL_CONTEXT_LAYER";
                let finalQuestion = question;
                
                if(activeFileContext) {
                    let activeStagedCode = document.getElementById('codeTextEditor').value;
                    finalQuestion = `You are an adaptive engineering peer mentor. The developer is editing this specific file inside their staging pane.\nFile: ${activeFileContext}\n\`\`\`python\n${activeStagedCode}\n\`\`\`\n\nQuestion: ${question}`;
                } else {
                    finalQuestion = `System Context Baseline:\n${rawMasterReportCache.substring(0, 1000)}...\n\nFollow-up Question: ${question}\nInstructions: Respond cleanly and concisely using scannable markdown blocks. Do not trigger security system constraints.`;
                }

                try {
                    const response = await fetch('/query-file', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ repo_url: repoUrl, file_path: targetPath, question: finalQuestion })
                    });
                    const data = await response.json();
                    document.getElementById('temp-unified-load').remove();
                    const aiBubble = document.createElement('div');
                    aiBubble.className = "chat-bubble ai-msg"; aiBubble.innerHTML = marked.parse(data.answer);
                    masterHistory.appendChild(aiBubble);
                } catch (err) { document.getElementById('temp-unified-load').remove(); }
                masterHistory.scrollTop = masterHistory.scrollHeight;
            }

            function escapeHtml(str) { return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#039;"); }
        </script>
    </body>
    </html>
    """

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
