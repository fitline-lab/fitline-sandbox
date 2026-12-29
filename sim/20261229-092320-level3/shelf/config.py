"""Settings for shelf. Each part holds the settings of one area."""

# Server
HOST = "127.0.0.1"
PORT = 8080
LOG_LIMIT = 100  # newest log entries kept

# Books
PAGE_SIZE = 20
MAX_PAGE_SIZE = 50
MAX_TITLE_LENGTH = 200
MAX_TAG_LENGTH = 20
MAX_TAGS = 5
MAX_DAMAGE_LENGTH = 100
ISBN_LENGTHS = (10, 13)
KEEP_REMOVED = 10  # removed books kept for GET /books/removed

# Ratings of books
MAX_STARS = 5
TOP_COUNT = 3

# Members
MAX_NAME_LENGTH = 100
MAX_HOLDS = 3  # books one member may wait for at once
MAX_EMAIL_LENGTH = 100

# Loans
LOAN_DAYS = 14
MAX_RENEWALS = 2
MAX_LOANS = 3  # books one member may have out at once
HISTORY_LIMIT = 50
POPULAR_COUNT = 3
FINE_PER_DAY = 25  # cents per day a book is back after its due day
MAX_FINE = 1000  # cents, the most one late return costs
