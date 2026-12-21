import os
import sqlite3
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

DB_FILE = "nexusdesk.db"
API_TOKEN = API_TOKEN = os.environ.get("API_TOKEN")

app = FastAPI(title="NexusDesk ITSM Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def verify_token(x_api_token: str = Header(default="")):
    if x_api_token != API_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid or missing API token")


def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tickets (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            requester TEXT NOT NULL,
            department TEXT DEFAULT 'General',
            category TEXT DEFAULT 'Software & M365',
            priority TEXT DEFAULT 'P3 - Medium',
            status TEXT DEFAULT 'Open',
            assignee TEXT DEFAULT 'Unassigned',
            updated TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ticket_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket_id TEXT NOT NULL,
            author TEXT DEFAULT 'Support Engineer',
            text TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS devices (
            id TEXT PRIMARY KEY,
            hostname TEXT,
            os TEXT,
            user TEXT,
            ip TEXT,
            cpu REAL DEFAULT 0,
            ram REAL DEFAULT 0,
            disk_free REAL DEFAULT 0,
            last_seen TEXT
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS commands (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id TEXT NOT NULL,
            command TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            output TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


init_db()


class TicketCreate(BaseModel):
    title: str
    description: Optional[str] = ""
    requester: str
    department: Optional[str] = "General"
    category: Optional[str] = "Software & M365"
    priority: Optional[str] = "P3 - Medium"


class TicketUpdate(BaseModel):
    status: Optional[str] = None
    priority: Optional[str] = None
    assignee: Optional[str] = None


class NoteCreate(BaseModel):
    author: Optional[str] = "Support Engineer"
    text: str


class Heartbeat(BaseModel):
    device_id: str
    hostname: str
    os: str
    user: str
    ip: str
    cpu: float
    ram: float
    disk_free: float


class CommandCreate(BaseModel):
    command: str


class CommandResult(BaseModel):
    output: str


@app.get("/")
def home():
    return {"status": "online", "service": "NexusDesk ITSM Backend", "auth": "enabled"}


@app.get("/api/tickets", dependencies=[Depends(verify_token)])
def list_tickets():
    conn = get_db()
    rows = conn.execute("SELECT * FROM tickets ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/tickets", dependencies=[Depends(verify_token)])
def create_ticket(t: TicketCreate):
    conn = get_db()
    count = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
    ticket_id = f"INC{10001 + count}"
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    conn.execute(
        "INSERT INTO tickets (id, title, description, requester, department, category, priority, status, assignee, updated) VALUES (?, ?, ?, ?, ?, ?, ?, 'Open', 'Unassigned', ?)",
        (ticket_id, t.title, t.description, t.requester, t.department, t.category, t.priority, now),
    )
    conn.commit()
    conn.close()
    return {"id": ticket_id, "status": "Open", "updated": now}


@app.patch("/api/tickets/{ticket_id}", dependencies=[Depends(verify_token)])
def update_ticket(ticket_id: str, u: TicketUpdate):
    conn = get_db()
    row = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Ticket not found")
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    conn.execute(
        "UPDATE tickets SET status = ?, priority = ?, assignee = ?, updated = ? WHERE id = ?",
        (u.status or row["status"], u.priority or row["priority"], u.assignee or row["assignee"], now, ticket_id),
    )
    conn.commit()
    conn.close()
    return {"id": ticket_id, "updated": now}


@app.get("/api/tickets/{ticket_id}/notes", dependencies=[Depends(verify_token)])
def get_ticket_notes(ticket_id: str):
    conn = get_db()
    rows = conn.execute("SELECT * FROM ticket_notes WHERE ticket_id = ? ORDER BY id DESC", (ticket_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/tickets/{ticket_id}/notes", dependencies=[Depends(verify_token)])
def add_ticket_note(ticket_id: str, n: NoteCreate):
    conn = get_db()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    conn.execute(
        "INSERT INTO ticket_notes (ticket_id, author, text, created_at) VALUES (?, ?, ?, ?)",
        (ticket_id, n.author or "Support Engineer", n.text, now),
    )
    conn.commit()
    conn.close()
    return {"ok": True, "created_at": now}


@app.get("/api/devices", dependencies=[Depends(verify_token)])
def list_devices():
    conn = get_db()
    rows = conn.execute("SELECT * FROM devices ORDER BY id").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/devices/heartbeat", dependencies=[Depends(verify_token)])
def device_heartbeat(h: Heartbeat):
    conn = get_db()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("""
        INSERT INTO devices (id, hostname, os, user, ip, cpu, ram, disk_free, last_seen)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            hostname=excluded.hostname,
            os=excluded.os,
            user=excluded.user,
            ip=excluded.ip,
            cpu=excluded.cpu,
            ram=excluded.ram,
            disk_free=excluded.disk_free,
            last_seen=excluded.last_seen
    """, (h.device_id, h.hostname, h.os, h.user, h.ip, h.cpu, h.ram, h.disk_free, now))
    conn.commit()
    conn.close()
    return {"ok": True, "last_seen": now}


@app.post("/api/devices/{device_id}/commands", dependencies=[Depends(verify_token)])
def queue_command(device_id: str, c: CommandCreate):
    conn = get_db()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur = conn.execute(
        "INSERT INTO commands (device_id, command, status, created_at) VALUES (?, ?, 'pending', ?)",
        (device_id, c.command, now),
    )
    cmd_id = cur.lastrowid
    conn.commit()
    conn.close()
    return {"id": cmd_id, "status": "pending"}


@app.get("/api/devices/{device_id}/commands", dependencies=[Depends(verify_token)])
def get_commands(device_id: str, status: Optional[str] = None):
    conn = get_db()
    if status:
        rows = conn.execute("SELECT * FROM commands WHERE device_id = ? AND status = ? ORDER BY id", (device_id, status)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM commands WHERE device_id = ? ORDER BY id DESC LIMIT 20", (device_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/commands/{cmd_id}/result", dependencies=[Depends(verify_token)])
def submit_command_result(cmd_id: int, r: CommandResult):
    conn = get_db()
    conn.execute("UPDATE commands SET status = 'done', output = ? WHERE id = ?", (r.output, cmd_id))
    conn.commit()
    conn.close()
    return {"ok": True}
# --- Active Directory (lab.local) Integration ---
import datetime as _ad_dt
import sqlite3 as _ad_sql
from fastapi import Header as _AdHeader, HTTPException as _AdHTTPException
from pydantic import BaseModel as _AdBaseModel

_AD_TOKEN = "YOUR_SECRET_API_TOKEN"
_AD_DB = "nexusdesk.db"

def _ad_conn():
    c = _ad_sql.connect(_AD_DB)
    c.row_factory = _ad_sql.Row
    return c

def _ad_auth(x_api_token: str = _AdHeader(None, alias="X-API-Token")):
    if x_api_token != _AD_TOKEN:
        raise _AdHTTPException(status_code=401, detail="Invalid API Token")

def _ad_init_db():
    c = _ad_conn()
    c.execute("""CREATE TABLE IF NOT EXISTS ad_users (
        sam TEXT PRIMARY KEY,
        name TEXT,
        enabled INTEGER,
        locked INTEGER,
        department TEXT,
        title TEXT,
        last_logon TEXT,
        updated_at TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS ad_jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sam TEXT,
        action TEXT,
        payload TEXT,
        status TEXT DEFAULT 'pending',
        output TEXT DEFAULT '',
        created_at TEXT,
        updated_at TEXT
    )""")
    c.commit()
    c.close()

_ad_init_db()

class _AdJobReq(_AdBaseModel):
    sam: str
    action: str
    payload: str = ""

class _AdJobResult(_AdBaseModel):
    status: str = "done"
    output: str = ""

@app.post("/api/ad/sync")
def ad_sync(users: list[dict], x_api_token: str = _AdHeader(None, alias="X-API-Token")):
    _ad_auth(x_api_token)
    now = _ad_dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c = _ad_conn()
    for u in users:
        c.execute(
            """INSERT OR REPLACE INTO ad_users
               (sam, name, enabled, locked, department, title, last_logon, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                str(u.get("sam", "")),
                str(u.get("name", "")),
                1 if u.get("enabled") else 0,
                1 if u.get("locked") else 0,
                str(u.get("department") or ""),
                str(u.get("title") or ""),
                str(u.get("last_logon") or ""),
                now,
            ),
        )
    c.commit()
    c.close()
    return {"ok": True, "synced": len(users)}

@app.get("/api/ad/users")
def ad_list_users(x_api_token: str = _AdHeader(None, alias="X-API-Token")):
    _ad_auth(x_api_token)
    c = _ad_conn()
    users = [dict(r) for r in c.execute("SELECT * FROM ad_users ORDER BY sam").fetchall()]
    jobs = [dict(r) for r in c.execute("SELECT * FROM ad_jobs ORDER BY id DESC LIMIT 20").fetchall()]
    c.close()
    return {"users": users, "jobs": jobs}

@app.post("/api/ad/jobs")
def ad_create_job(req: _AdJobReq, x_api_token: str = _AdHeader(None, alias="X-API-Token")):
    _ad_auth(x_api_token)
    if req.action not in ("unlock", "enable", "disable", "reset_password", "create_user", "delete_user", "create_user", "delete_user"):
        raise _AdHTTPException(status_code=400, detail="Unsupported AD action")
    now = _ad_dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c = _ad_conn()
    cur = c.execute(
        "INSERT INTO ad_jobs (sam, action, payload, status, created_at, updated_at) VALUES (?, ?, ?, 'pending', ?, ?)",
        (req.sam, req.action, req.payload, now, now),
    )
    c.commit()
    jid = cur.lastrowid
    c.close()
    return {"ok": True, "id": jid}

@app.get("/api/ad/jobs/pending")
def ad_pending_jobs(x_api_token: str = _AdHeader(None, alias="X-API-Token")):
    _ad_auth(x_api_token)
    c = _ad_conn()
    rows = [dict(r) for r in c.execute("SELECT * FROM ad_jobs WHERE status='pending' ORDER BY id ASC").fetchall()]
    c.close()
    return {"jobs": rows}

@app.post("/api/ad/jobs/{job_id}/result")
def ad_job_result(job_id: int, res: _AdJobResult, x_api_token: str = _AdHeader(None, alias="X-API-Token")):
    _ad_auth(x_api_token)
    now = _ad_dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c = _ad_conn()
    c.execute("UPDATE ad_jobs SET status=?, output=?, updated_at=? WHERE id=?", (res.status, res.output, now, job_id))
    c.commit()
    c.close()
    return {"ok": True}



@app.delete("/api/tickets/{ticket_id}")
def delete_ticket_permanent(ticket_id: str, x_api_token: str = _AdHeader(None, alias="X-API-Token")):
    _ad_auth(x_api_token)
    c = _ad_conn()
    c.execute("DELETE FROM ticket_notes WHERE ticket_id = ?", (ticket_id,))
    c.execute("DELETE FROM tickets WHERE id = ?", (ticket_id,))
    c.commit()
    c.close()
    return {"ok": True, "deleted": ticket_id}

# --- JSM Module 2: Service Requests & Change Management ---
def _chg_init():
    c = _ad_conn()
    c.execute("""CREATE TABLE IF NOT EXISTS changes (
        id TEXT PRIMARY KEY,
        type TEXT,
        title TEXT,
        requester TEXT,
        risk TEXT,
        status TEXT DEFAULT 'Pending Approval',
        description TEXT DEFAULT '',
        approver TEXT DEFAULT '',
        created_at TEXT,
        updated_at TEXT
    )""")
    c.commit()
    c.close()

_chg_init()

class _ChgCreate(_AdBaseModel):
    type: str = "Service Request"
    title: str
    requester: str
    risk: str = "Medium"
    description: str = ""

class _ChgDecision(_AdBaseModel):
    status: str
    approver: str = "Manager"

@app.get("/api/changes")
def list_changes(x_api_token: str = _AdHeader(None, alias="X-API-Token")):
    _ad_auth(x_api_token)
    c = _ad_conn()
    items = [dict(r) for r in c.execute("SELECT * FROM changes ORDER BY created_at DESC").fetchall()]
    c.close()
    return {"items": items}

@app.post("/api/changes")
def create_change(req: _ChgCreate, x_api_token: str = _AdHeader(None, alias="X-API-Token")):
    _ad_auth(x_api_token)
    now = _ad_dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    prefix = "SRQ" if "Service" in req.type else "CHG"
    c = _ad_conn()
    cnt = c.execute("SELECT COUNT(*) FROM changes").fetchone()[0] + 1
    cid = f"{prefix}{1000 + cnt}"
    c.execute(
        """INSERT INTO changes (id, type, title, requester, risk, status, description, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, 'Pending Approval', ?, ?, ?)""",
        (cid, req.type, req.title, req.requester, req.risk, req.description, now, now),
    )
    c.commit()
    c.close()
    return {"ok": True, "id": cid}

@app.post("/api/changes/{cid}/decision")
def decide_change(cid: str, req: _ChgDecision, x_api_token: str = _AdHeader(None, alias="X-API-Token")):
    _ad_auth(x_api_token)
    if req.status not in ("Approved", "Rejected", "Completed", "Pending Approval"):
        raise _AdHTTPException(status_code=400, detail="Invalid status")
    now = _ad_dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c = _ad_conn()
    c.execute("UPDATE changes SET status=?, approver=?, updated_at=? WHERE id=?", (req.status, req.approver, now, cid))
    c.commit()
    c.close()
    return {"ok": True}

@app.delete("/api/changes/{cid}")
def delete_change_item(cid: str, x_api_token: str = _AdHeader(None, alias="X-API-Token")):
    _ad_auth(x_api_token)
    c = _ad_conn()
    c.execute("DELETE FROM changes WHERE id=?", (cid,))
    c.commit()
    c.close()
    return {"ok": True}

# --- JSM Module 3: Assets / CMDB ---
def _asset_init():
    c = _ad_conn()
    c.execute("""CREATE TABLE IF NOT EXISTS assets (
        id TEXT PRIMARY KEY,
        name TEXT,
        category TEXT,
        serial_no TEXT DEFAULT '',
        owner TEXT DEFAULT '',
        location TEXT DEFAULT '',
        status TEXT DEFAULT 'In Use',
        warranty_end TEXT DEFAULT '',
        notes TEXT DEFAULT '',
        created_at TEXT
    )""")
    c.commit()
    c.close()

_asset_init()

class _AssetCreate(_AdBaseModel):
    name: str
    category: str = "Desktop"
    serial_no: str = ""
    owner: str = ""
    location: str = ""
    status: str = "In Use"
    warranty_end: str = ""
    notes: str = ""

@app.get("/api/assets")
def list_assets(x_api_token: str = _AdHeader(None, alias="X-API-Token")):
    _ad_auth(x_api_token)
    c = _ad_conn()
    items = [dict(r) for r in c.execute("SELECT * FROM assets ORDER BY created_at DESC").fetchall()]
    c.close()
    return {"items": items}

@app.post("/api/assets")
def create_asset(req: _AssetCreate, x_api_token: str = _AdHeader(None, alias="X-API-Token")):
    _ad_auth(x_api_token)
    now = _ad_dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c = _ad_conn()
    cnt = c.execute("SELECT COUNT(*) FROM assets").fetchone()[0] + 1
    aid = f"AST-{1000 + cnt}"
    c.execute(
        """INSERT INTO assets (id, name, category, serial_no, owner, location, status, warranty_end, notes, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (aid, req.name, req.category, req.serial_no, req.owner, req.location, req.status, req.warranty_end, req.notes, now),
    )
    c.commit()
    c.close()
    return {"ok": True, "id": aid}

@app.delete("/api/assets/{aid}")
def delete_asset_item(aid: str, x_api_token: str = _AdHeader(None, alias="X-API-Token")):
    _ad_auth(x_api_token)
    c = _ad_conn()
    c.execute("DELETE FROM assets WHERE id=?", (aid,))
    c.commit()
    c.close()
    return {"ok": True}

