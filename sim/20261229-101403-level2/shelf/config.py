"""Settings for shelf. Each part holds the settings of one area."""

# Server
HOST = "127.0.0.1"
PORT = 8080
LOG_LIMIT = 100  # newest log entries kept

# Books
PAGE_SIZE = 20
MAX_STARS = 5
TOP_COUNT = 3
MAX_PAGE_SIZE = 50
MAX_TITLE_LENGTH = 200
MAX_TAG_LENGTH = 20
MAX_TAGS = 5
MAX_REFERENCE_BOOKS = 20
MAX_DAMAGE_LENGTH = 100
ISBN_LENGTHS = (10, 13)
KEEP_REMOVED = 10  # removed books kept, the latest removed first

# Members
MAX_NAME_LENGTH = 100
MAX_EMAIL_LENGTH = 100
MAX_HOLDS = 3  # books one member may wait for at a time

# Loans
MAX_LOANS = 3  # books one member may have out at a time
LOAN_DAYS = 14
MAX_RENEWALS = 2
HISTORY_LIMIT = 50  # loans GET /history answers with, the latest
POPULAR_COUNT = 3  # books GET /stats and the popular list name
# Money is a whole number of cents.
FINE_PER_DAY = 25
MAX_FINE = 1000
