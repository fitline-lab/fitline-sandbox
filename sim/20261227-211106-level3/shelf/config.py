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
ISBN_LENGTHS = (10, 13)

# Members
MAX_NAME_LENGTH = 100
MAX_EMAIL_LENGTH = 100
MAX_HOLDS = 3  # books one member may wait for at once

# Loans
MAX_LOANS = 3  # books one member may have out at once
LOAN_DAYS = 14
MAX_RENEWALS = 2
FINE_PER_DAY = 25  # cents a day a book is returned late
MAX_FINE = 1000  # cents, the most one late return costs
