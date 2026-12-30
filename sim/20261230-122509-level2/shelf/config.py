"""Settings for shelf. Each part holds the settings of one area."""

# Server
HOST = "127.0.0.1"
PORT = 8080
LOG_LIMIT = 100

# Books
PAGE_SIZE = 20
MAX_PAGE_SIZE = 50
MAX_TITLE_LENGTH = 200
MAX_STARS = 5
TOP_COUNT = 3
MAX_TAG_LENGTH = 20
MAX_TAGS = 5
MAX_REFERENCE_BOOKS = 20
MAX_DAMAGE_LENGTH = 100
ISBN_LENGTHS = (10, 13)
# GET /books/removed lists the latest this many removed books.
KEEP_REMOVED = 10

# Members
MAX_NAME_LENGTH = 100
MAX_EMAIL_LENGTH = 100
# A member may have this many holds on books at once.
MAX_HOLDS = 3

# Loans
# A member may have this many books out at once.
MAX_LOANS = 3
LOAN_DAYS = 14
# A late return costs this much per day late, in cents, and at most MAX_FINE.
FINE_PER_DAY = 25
MAX_FINE = 1000
MAX_RENEWALS = 2
# GET /history and the history command show at most this many loans.
HISTORY_LIMIT = 50
# GET /stats lists this many of the most lent books.
POPULAR_COUNT = 3
