"""Settings for shelf. Each part holds the settings of one area."""

import os


# Server
HOST = "127.0.0.1"
PORT = int(os.environ.get("SHELF_PORT", "8080"))

# Books
MAX_TITLE_LENGTH = 200
PAGE_SIZE = 20  # books per page in GET /books

# Members
MAX_NAME_LENGTH = 100
