"""Settings for shelf. Each part holds the settings of one area."""

# Server
HOST = "127.0.0.1"
PORT = 8080

# Books
PAGE_SIZE = 20
MAX_PAGE_SIZE = 50
MAX_TITLE_LENGTH = 200
MAX_REFERENCE_BOOKS = 20
MAX_TAG_LENGTH = 20
MAX_TAGS = 5
ISBN_LENGTHS = (10, 13)

# Members
MAX_NAME_LENGTH = 100
MAX_HOLDS = 3

# Loans
LOAN_DAYS = 14
MAX_RENEWALS = 2
MAX_LOANS = 3
FINE_PER_DAY = 25  # cents
MAX_FINE = 1000  # cents
