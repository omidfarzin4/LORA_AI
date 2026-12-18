import asyncio
from azure.identity import DeviceCodeCredential
from msgraph import GraphServiceClient

cred = DeviceCodeCredential(client_id="<your client id>", tenant_id="consumers")  # or "organizations"
client = GraphServiceClient(cred, scopes=["Files.Read.All", "User.Read"])

async def main():
    me = await client.me.get()
    print(me.display_name)
    drive = await client.me.drive.get()
    root = await client.drives.by_drive_id(drive.id).items.by_drive_item_id("root:/Startup/Knowledge:").get()
    print(root.id, root.name)

asyncio.run(main())