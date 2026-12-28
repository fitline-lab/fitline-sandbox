"""Settings for shelf. Each part holds the settings of one area."""

# Server
HOST = "127.0.0.1"
PORT = 8080
LOG_LIMIT = 100

# Books
MAX_STARS = 5
TOP_COUNT = 3
KEEP_REMOVED = 10
PAGE_SIZE = 20
MAX_TAG_LENGTH = 20
MAX_TAGS = 5
MAX_PAGE_SIZE = 50
MAX_TITLE_LENGTH = 200
MAX_DAMAGE_LENGTH = 100
ISBN_LENGTHS = (10, 13)
MAX_REFERENCE_BOOKS = 20

# Members
MAX_HOLDS = 3
MAX_NAME_LENGTH = 100
MAX_EMAIL_LENGTH = 100

# Loans
LOAN_DAYS = 14
MAX_RENEWALS = 2
MAX_LOANS = 3
HISTORY_LIMIT = 50
POPULAR_COUNT = 3
FINE_PER_DAY = 25  # cents for each day a book is late
MAX_FINE = 1000  # cents, the most one late return costs
