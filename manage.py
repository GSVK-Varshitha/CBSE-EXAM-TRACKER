"""Admin tools.

  python manage.py backup
  python manage.py reset-password USERNAME
"""
import getpass
import sys
from datetime import datetime

from werkzeug.security import generate_password_hash

import database
from app import HASH_METHOD, create_app


def main(args):
    app = create_app()
    db = database.connect(app.config["DATABASE"])
    if args == ["backup"]:
        target = f"{app.config['DATABASE']}.{datetime.now():%Y%m%d-%H%M%S}.bak"
        copy = database.connect(target)
        db.backup(copy)  # safe while the server is running
        copy.close()
        print("Saved", target)
    elif len(args) == 2 and args[0] == "reset-password":
        password = getpass.getpass("New password (8+ characters): ")
        if not 8 <= len(password) <= 128:
            sys.exit("Password must be 8 to 128 characters.")
        with db:
            cursor = db.execute(
                "UPDATE users SET password_hash = ?, session_version = session_version + 1 "
                "WHERE username = ?", (generate_password_hash(password, HASH_METHOD), args[1]))
            db.execute("DELETE FROM login_attempts")
        print("Password changed." if cursor.rowcount else "No such user.")
    else:
        print(__doc__)
    db.close()


if __name__ == "__main__":
    main(sys.argv[1:])
