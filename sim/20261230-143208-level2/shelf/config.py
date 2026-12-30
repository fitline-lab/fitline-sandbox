"""Settings for shelf. Each part holds the settings of one area."""

# Server
HOST = "127.0.0.1"
PORT = 8080
LOG_LIMIT = 100  # entries kept in the log, the newest ones

# Books
PAGE_SIZE = 20
MAX_STARS = 5
TOP_COUNT = 3
MAX_PAGE_SIZE = 50
MAX_STARS = 5
TOP_COUNT = 3
MAX_TITLE_LENGTH = 200
MAX_DAMAGE_LENGTH = 100
MAX_REFERENCE_BOOKS = 20
ISBN_LENGTHS = (10, 13)
MAX_TAG_LENGTH = 20
MAX_TAGS = 5
KEEP_REMOVED = 10  # removed books kept for GET /books/removed

# Members
MAX_NAME_LENGTH = 100
MAX_HOLDS = 3  # books one member may wait for at once
MAX_EMAIL_LENGTH = 100

# Loans
MAX_LOANS = 3
LOAN_DAYS = 14
MAX_RENEWALS = 2
FINE_PER_DAY = 25  # cents a day a book is returned late
MAX_FINE = 1000  # cents, the most one late return costs
HISTORY_LIMIT = 50  # loans the history shows, the latest ones
POPULAR_COUNT = 3  # books the stats list as popular
