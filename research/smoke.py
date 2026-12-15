from pathlib import Path
MEDIA = Path(__file__).resolve().parent / 'testmedia'
import sys, json
sys.path.insert(0, r".")
from mcp_server import execute_tool
r = execute_tool("create_draft", {"width":1920,"height":1080}); print(r)
did = r["result"]["draft_id"] if "result" in r else r.get("draft_id")
print(execute_tool("add_video", {"draft_id":did,"video_url":str(MEDIA / "clipA.mp4"),"start":0,"end":6}))
print(execute_tool("add_video", {"draft_id":did,"video_url":str(MEDIA / "clipB.mp4"),"start":0,"end":5,"target_start":6}))
print(execute_tool("add_text", {"draft_id":did,"text":"MCP smoke test","start":0,"end":4,"font_size":12,"font_color":"#FFDD00"}))
print(execute_tool("save_draft", {"draft_id":did,"project_name":"mcp_smoke_upstream"}))
