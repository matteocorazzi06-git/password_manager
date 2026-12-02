import datetime as dt
import logging 
import os
import shutil
import sqlite3
from contextlib import closing

from cryptography.fernet import InvalidToken 

from crypto_utils import decrypt_message, encrypt_message
from config import DB_PATH, VAULT_FILE

#log col nome del modulo corrente
log = logging.getLogger(__name__)

def _get_curr_date():
    return dt.date.today().strftime("%d/%m/%Y")

#return oggetto di connessione al db
def _connect():
    return sqlite3.connect(DB_PATH)

#inizializzazione del database sqlite3 con context manager e close 
# (termina connessione in caso di errori senza problemi)
def init_storage():
    try:
#doppio context manager, esterno per chiusura connessione garantita
#interno per garantire che vengano salvati i dati oppure non ci siano problemi in caso non 
#vengano salvati
        with closing(_connect()) as conn, conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS passwords (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                password TEXT NOT NULL,
                date TEXT NOT NULL
                )
            """)
            return True
    except sqlite3.Error:
        log.exception("Failed to initialize storage")
        return False 

def list_entries(search = ""):
    if not os.path.exists(DB_PATH):
        return []
    query = "SELECT id,username,date FROM passwords"
    params = ()
    if search:
        query += "WHERE username LIKE ? ESCAPE \\"
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        params = (f"%{escaped}%",)
    query += " ORDER BY id ASC"
    try:
        with closing(_connect()) as conn:
            rows = conn.execute(query, params).fetchall()
    except sqlite3.Error:
        log.exception("list_entries fallita")
        return []
    return [{"id": r[0], "username": r[1], "date": r[2]} for r in rows]

def get_password(record_id,key):
    try: 
        with closing(_connect()) as conn:
            row = conn.execute(
                "SELECT password FROM passwords WHERE id = ?",(record_id,)
            ).fetchone()
    except sqlite3.Error:
        log.exception("Errore di lettura password")
        return None
    if row is None:
        return None
    try: 
        return decrypt_message(row[0],key)
    except InvalidToken:
        log.error("Decifratura fallita per id =%s (errore chiave o dato compromesso)",record_id)
        raise 



def add(username, password, key):
    try:
        init_storage()
        encrypted = encrypt_message(password, key)
        with closing(_connect())as conn,conn:
            conn.execute(
                "INSERT INTO passwords (username,password,date) VALUES (?,?,?)",
                (username,encrypted, _get_curr_date())
            )
            return True
    except sqlite3.Error:
        log.exception("failed to add password")
        return False 

def update(record_id, new_username, new_password, key):
    if not os.path.exists(DB_PATH):
        return False 
    try:
        encrypted = encrypt_message(new_password,key)
        with closing(_connect()) as conn,conn:
            cur = conn.execute(
                "UPDATE passwords SET username = ?, password = ?, date = ?, WHERE id = ?",
                (new_username, encrypted, encrypted, _get_curr_date(), record_id),
            )
            return cur.rowcount == 1
    except sqlite3.Error:
        log.exception("Failed delete")
        return False


def delete(record_id):

    if not os.path.exists(DB_PATH):
        return False
    try:
        with closing(_connect()) as conn,conn:
            cur = conn.execute("DELETE FROM passwords WHERE id = ?", (record_id,))
            return cur.rowcount == 1 
    except sqlite3.Error:
        log.exception("Delete fallita")
        return False 


def export_backup(destination_path):
    if not os.path.exists(DB_PATH) or not os.path.exists(VAULT_FILE):
        return False
    try:
        with closing(_connect()) as src, closing(sqlite3.connect(destination_path)) as dst:
            src.backup(dst)
        shutil.copy(VAULT_FILE, destination_path + ".vault")
        return True 
    except (sqlite3.Error,OSError):
        log.exception("Export_backup failed")
        return False 


#legacy mapping

initialize_db = init_storage
get_all_passwords = list_entries
add_password = add
update_password = update
delete_password_index = delete
export_csv_backup = export_backup 

    
