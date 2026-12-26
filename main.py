import os
import sys
import json
import time
import asyncio
import traceback
import discord
from discord import Client, Intents
from utils.cloner import Cloner, logs
from utils.panel import Panel, Panel_Run
from rich.prompt import Prompt, Confirm
from time import sleep

with open("./utils/config.json", "r") as json_file:
    data = json.load(json_file)

os.system('cls' if os.name == 'nt' else 'clear')

client = None

# ======================================================================
#  إعدادات البصمة — مطابقة تماماً لأداة JS (Chrome 159 / Android 10)
#  ⚠️ هذه القيم يجب أن تطابق المتصفح الذي نسخت منه التوكن
# ======================================================================
FINGERPRINT = {
    "user_agent": (
        "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/159.0.0.0 Mobile Safari/537.36"
    ),
    # ترويسات Client Hints — ضرورية لتطابق Chrome Mobile على Android
    "sec_ch_ua": '"Chromium";v="159", "Google Chrome";v="159", "Not?A_Brand";v="24"',
    "sec_ch_ua_mobile": "?1",              # ?1 = موبايل
    "sec_ch_ua_platform": '"Android"',     # منصة أندرويد
    "accept_language": "ar,en-US;q=0.9,en;q=0.8",
    # رقم build حديث (مستخرج من discord.com/app)
    "client_build_number": 700817,
    # خصائص super properties (تُرسل ضمن X-Super-Properties)
    "os": "Android",
    "browser": "Chrome",
    "device": "",
    "client_version": "0.0.327",
}


def build_headers():
    """يبني ترويسات REST المطابقة لمتصفح Chrome Mobile على Android."""
    return {
        "User-Agent": FINGERPRINT["user_agent"],
        "Accept-Language": FINGERPRINT["accept_language"],
        "Sec-CH-UA": FINGERPRINT["sec_ch_ua"],
        "Sec-CH-UA-Mobile": FINGERPRINT["sec_ch_ua_mobile"],
        "Sec-CH-UA-Platform": FINGERPRINT["sec_ch_ua_platform"],
        "Origin": "https://discord.com",
        "Referer": "https://discord.com/channels/@me",
    }


def build_super_properties():
    """
    X-Super-Properties يُرسل مع كل طلب إلى دسكورد.
    يجب أن يحتوي os/browser/build_number المطابقة للبصمة.
    """
    import base64
    sp = {
        "os": FINGERPRINT["os"],
        "browser": FINGERPRINT["browser"],
        "device": FINGERPRINT["device"],
        "system_locale": FINGERPRINT["accept_language"],
        "browser_user_agent": FINGERPRINT["user_agent"],
        "browser_version": "159.0.0.0",
        "os_version": "10",
        "referrer": "",
        "referring_domain": "",
        "referrer_current": "",
        "referring_domain_current": "",
        "release_channel": "stable",
        "client_build_number": FINGERPRINT["client_build_number"],
        "client_event_source": None,
    }
    return base64.b64encode(json.dumps(sp, separators=(",", ":")).encode()).decode()


# ----------------------------------------------------------------------
#  إنشاء العميل مع دعم البروكسي (HTTP/HTTPS/SOCKS5)
# ----------------------------------------------------------------------
def build_client(config):
    proxy_cfg = config.get("proxy", {}) or {}

    # بناء الترويسات الكاملة + super properties
    headers = build_headers()
    headers["X-Super-Properties"] = build_super_properties()

    if not proxy_cfg.get("enabled"):
        print("> No proxy configured. Connecting directly...")
        return Client(
            intents=Intents.all(),
            headers=headers,
            user_agent=FINGERPRINT["user_agent"],
        )

    ptype = (proxy_cfg.get("type") or "http").lower().strip()
    host = (proxy_cfg.get("host") or "").strip()
    port = str(proxy_cfg.get("port") or "").strip()
    user = (proxy_cfg.get("username") or "").strip()
    password = (proxy_cfg.get("password") or "").strip()

    if not host or not port:
        print("> Proxy enabled but host/port missing. Connecting directly...")
        return Client(
            intents=Intents.all(),
            headers=headers,
            user_agent=FINGERPRINT["user_agent"],
        )

    print(f"> Using {ptype.upper()} proxy at {host}:{port}")

    if ptype in ("socks5", "socks4"):
        try:
            from aiohttp_socks import ProxyConnector, ProxyType
        except ImportError:
            print("> aiohttp_socks غير مثبتة. نفّذ: pip install aiohttp_socks")
            return Client(
                intents=Intents.all(),
                headers=headers,
                user_agent=FINGERPRINT["user_agent"],
            )

        connector = ProxyConnector(
            proxy_type=ProxyType.SOCKS5 if ptype == "socks5" else ProxyType.SOCKS4,
            host=host,
            port=int(port),
            username=user or None,
            password=password or None,
            rdns=True,
        )
        return Client(
            intents=Intents.all(),
            connector=connector,
            headers=headers,
            user_agent=FINGERPRINT["user_agent"],
        )

    if user and password:
        proxy_url = f"{ptype}://{user}:{password}@{host}:{port}"
    else:
        proxy_url = f"{ptype}://{host}:{port}"

    return Client(
        intents=Intents.all(),
        proxy=proxy_url,
        headers=headers,
        user_agent=FINGERPRINT["user_agent"],
    )


def clear(option=False):
    sleep(1)
    os.system('cls' if os.name == 'nt' else 'clear')
    if option:
        user = client.user
        guild = client.get_guild(int(INPUT_GUILD_ID))
        Panel_Run(guild, user)
    else:
        Panel()


# ----------------------------------------------------------------------
# العملية الرئيسية للنسخ — محمية بالكامل من التوقف
# ----------------------------------------------------------------------
async def clone_server():
    start_time = time.time()
    guild_from = client.get_guild(int(INPUT_GUILD_ID))
    print(" ")
    guild_to = client.get_guild(int(GUILD))

    if guild_from is None:
        print("> [ERROR] لم يتم العثور على السيرفر المصدر. تأكد أنك عضو فيه.")
        return
    if guild_to is None:
        print("> [ERROR] لم يتم العثور على السيرفر الهدف. تحقق من الـ ID.")
        return

    # كل مرحلة محمية بشكل مستقل حتى لا يوقف فشل أحدها البقية
    try:
        await Cloner.guild_create(guild_to, guild_from)
    except Exception as e:
        print(f"> [ERROR] guild_create: {e}")

    if data["copy_settings"]["roles"]:
        try:
            await Cloner.roles_create(guild_to, guild_from)
        except Exception as e:
            print(f"> [ERROR] roles_create: {e}")

    if data["copy_settings"]["categories"]:
        try:
            await Cloner.categories_create(guild_to, guild_from)
        except Exception as e:
            print(f"> [ERROR] categories_create: {e}")

    if data["copy_settings"]["channels"]:
        try:
            await Cloner.channels_create(guild_to, guild_from)
        except Exception as e:
            print(f"> [ERROR] channels_create: {e}")

    if data["copy_settings"]["emojis"]:
        try:
            await Cloner.emojis_create(guild_to, guild_from)
        except Exception as e:
            print(f"> [ERROR] emojis_create: {e}")

    elapsed = round(time.time() - start_time, 2)
    print(f"\n> Done Cloning Server in {elapsed} seconds")


# ----------------------------------------------------------------------
# الأحداث
# ----------------------------------------------------------------------
async def on_ready():
    clear(True)
    print(f"> Logged in as {client.user}")
    print(f"> Fingerprint UA: {FINGERPRINT['user_agent'][:70]}...")
    print(f"> Build number: {FINGERPRINT['client_build_number']}")
    try:
        await clone_server()
    except Exception as e:
        print(f"> [FATAL] Cloning crashed: {e}")
        traceback.print_exc()
    finally:
        print("\n> انتهت عملية النسخ. يمكنك إغلاق الأداة الآن.")


# ----------------------------------------------------------------------
# واجهة الإعدادات التفاعلية
# ----------------------------------------------------------------------
class ClonerBot:

    def __init__(self):
        self.INPUT_GUILD_ID = None
        with open("./utils/config.json", "r") as json_file:
            self.data = json.load(json_file)

    def clear(self):
        sleep(1)
        os.system('cls' if os.name == 'nt' else 'clear')
        Panel()

    def edit_config(self, option, value, copy_settings=False):
        if copy_settings:
            self.data["copy_settings"][option] = value
        else:
            self.data[option] = value
        with open("./utils/config.json", "w") as json_file:
            json.dump(self.data, json_file, indent=4)

    def edit_settings_function(self):
        print("\nDo you want to copy:")
        categories = Confirm.ask("> Categories?")
        channels = Confirm.ask("> Channels?")
        roles = Confirm.ask("> Roles?")
        emojis = Confirm.ask("> Emojis?")
        for option in ["categories", "channels", "roles", "emojis"]:
            self.edit_config(option, locals()[option], copy_settings=True)

    def edit_proxy(self):
        enable = Confirm.ask("\n> Do you want to use a proxy?")
        self.data.setdefault("proxy", {})
        self.data["proxy"]["enabled"] = enable

        if enable:
            ptype = Prompt.ask(
                "> Proxy type [http/https/socks5/socks4]",
                default=self.data["proxy"].get("type", "http") or "http",
            ).lower().strip()
            host = Prompt.ask(
                "> Proxy host (e.g. 127.0.0.1)",
                default=self.data["proxy"].get("host", "") or "",
            ).strip()
            port = Prompt.ask(
                "> Proxy port (e.g. 8080)",
                default=str(self.data["proxy"].get("port", "") or ""),
            ).strip()
            user = Prompt.ask(
                "> Proxy username (leave empty if none)",
                default=self.data["proxy"].get("username", "") or "",
            ).strip()
            password = Prompt.ask(
                "> Proxy password (leave empty if none)",
                default=self.data["proxy"].get("password", "") or "",
            ).strip()

            self.data["proxy"].update({
                "type": ptype,
                "host": host,
                "port": port,
                "username": user,
                "password": password,
            })
        else:
            self.data["proxy"].update({
                "host": "",
                "port": "",
                "username": "",
                "password": "",
            })

        with open("./utils/config.json", "w") as json_file:
            json.dump(self.data, json_file, indent=4)

    def main(self):
        self.clear()
        if self.data["token"] == False or not self.data.get("token"):
            self.TOKEN = Prompt.ask("\n> Enter your Token")
            sleep(0.5)
        else:
            print("> Token Found")
            self.TOKEN = self.data["token"]
        self.clear()

        edit_settings = Confirm.ask("\n> Do you want to edit the settings?")
        self.clear()
        if edit_settings:
            self.edit_settings_function()
        self.clear()

        edit_proxy = Confirm.ask("\n> Do you want to edit proxy settings?")
        if edit_proxy:
            self.edit_proxy()
        self.clear()

        self.GUILD = Prompt.ask(
            '\n> Enter the Server ID you want to edit (Create a Server Manully)'
        )
        sleep(0.5)

        self.INPUT_GUILD_ID = Prompt.ask(
            "\n> Enter the Server ID you want to copy from"
        )
        sleep(0.5)

        return self.INPUT_GUILD_ID, self.TOKEN, self.GUILD


# ----------------------------------------------------------------------
# نقطة البداية
# ----------------------------------------------------------------------
if __name__ == "__main__":
    INPUT_GUILD_ID, TOKEN, GUILD = ClonerBot().main()

    with open("./utils/config.json", "r") as json_file:
        data = json.load(json_file)

    client = build_client(data)

    # تسجيل الأحداث
    client.event(on_ready)

    @client.event
    async def on_error(event, *args, **kwargs):
        """يلتقط أي استثناء غير معالج داخل الأحداث ويمنع إيقاف العميل."""
        print(f"\n> [BACKGROUND ERROR] in event {event}")
        traceback.print_exc()

    try:
        # ⚠️ discord.py-self: لا تستخدم bot=False
        client.run(TOKEN)
        clear()
    except discord.LoginFailure as e:
        print(f"> [LoginFailure] {e}")
        print("> التوكن غير صالح أو بصمة العميل غير مطابقة.")
        print("> تأكد من: 1) USER_AGENT 2) Sec-CH-UA 3) client_build_number 4) X-Super-Properties")
        data["token"] = False
        with open("./utils/config.json", "w") as json_file:
            json.dump(data, json_file, indent=4)
    except Exception as e:
        print(e)
        print("> Invalid Token or Proxy Error")
        data["token"] = False
        with open("./utils/config.json", "w") as json_file:
            json.dump(data, json_file, indent=4)
