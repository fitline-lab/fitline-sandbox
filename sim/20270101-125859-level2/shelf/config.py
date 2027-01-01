"""Settings for shelf. Each part holds the settings of one area."""

# Server
HOST = "127.0.0.1"
PORT = 8080
LOG_LIMIT = 100

# Books
PAGE_SIZE = 20
MAX_PAGE_SIZE = 50
MAX_TAG_LENGTH = 20
MAX_TAGS = 5
MAX_STARS = 5
TOP_COUNT = 3
MAX_TITLE_LENGTH = 200
ISBN_LENGTHS = (10, 13)
KEEP_REMOVED = 10

# Members
MAX_NAME_LENGTH = 100
MAX_EMAIL_LENGTH = 100

# Loans
MAX_LOANS = 3
