"""Settings for shelf. Each part holds the settings of one area."""

# Server
HOST = "127.0.0.1"
PORT = 8080

# Books
PAGE_SIZE = 20
MAX_PAGE_SIZE = 50
MAX_TITLE_LENGTH = 200
MAX_TAG_LENGTH = 20
MAX_TAGS = 5
MAX_STARS = 5
TOP_COUNT = 3
MAX_REFERENCE_BOOKS = 20
ISBN_LENGTHS = (10, 13)

# Members
MAX_NAME_LENGTH = 100
MAX_HOLDS = 3  # books one member may wait for at once

# Loans
MAX_LOANS = 3  # books one member may have out at once
LOAN_DAYS = 14
MAX_RENEWALS = 2
HISTORY_LIMIT = 50  # loans one history answer lists, the latest first
POPULAR_COUNT = 3  # books the stats list as popular
