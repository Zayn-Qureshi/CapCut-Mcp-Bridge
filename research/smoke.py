import sys, json
sys.path.insert(0, r".")
from mcp_server import execute_tool
r = execute_tool("create_draft", {"width":1920,"height":1080}); print(r)
did = r["result"]["draft_id"] if "result" in r else r.get("draft_id")
print(execute_tool("add_video", {"draft_id":did,"video_url":r"C:\Users\HP\AppData\Roaming\Claude\scratch-workspaces\82949bc9-c435-4b4d-8bd8-02a51abedae1\83d65edc-e086-4104-89c0-8c584687af85\scratch-2026-12-14-1d8eec\testmedia\clipA.mp4","start":0,"end":6}))
print(execute_tool("add_video", {"draft_id":did,"video_url":r"C:\Users\HP\AppData\Roaming\Claude\scratch-workspaces\82949bc9-c435-4b4d-8bd8-02a51abedae1\83d65edc-e086-4104-89c0-8c584687af85\scratch-2026-12-14-1d8eec\testmedia\clipB.mp4","start":0,"end":5,"target_start":6}))
print(execute_tool("add_text", {"draft_id":did,"text":"MCP smoke test","start":0,"end":4,"font_size":12,"font_color":"#FFDD00"}))
print(execute_tool("save_draft", {"draft_id":did,"project_name":"mcp_smoke_upstream"}))
