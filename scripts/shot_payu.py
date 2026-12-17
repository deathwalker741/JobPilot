import asyncio
import json
import base64
import websockets

async def capture():
    ws_url = "ws://127.0.0.1:9222/devtools/page/EBB3DE5536EE7C4EBE68F963B580DA08"
    async with websockets.connect(ws_url) as ws:
        req = {
            "id": 1,
            "method": "Page.captureScreenshot",
            "params": {"format": "png"}
        }
        await ws.send(json.dumps(req))
        res = json.loads(await ws.recv())
        if "result" in res and "data" in res["result"]:
            with open("data/generated/proof_cdp_sap_payu.png", "wb") as f:
                f.write(base64.b64decode(res["result"]["data"]))
            print("Proof screenshot successfully saved to data/generated/proof_cdp_sap_payu.png")
        else:
            print("Response:", res)

if __name__ == '__main__':
    asyncio.run(capture())
