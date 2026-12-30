"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models


def book_json(book):
    rating, count = models.book_rating(book.id)
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "rating": rating,
        "ratings": count,
    }


def rated_books():
    """The books that have a rating, as (rating, book) pairs."""
    pairs = []
    for book in models.BOOKS:
        rating, _ = models.book_rating(book.id)
        if rating is not None:
            pairs.append((rating, book))
    return pairs


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
    }


def loan_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
    }


def list_books(body, query):
    books = list(models.BOOKS)
    if "min_rating" in query:
        minimum = parse_stars(query["min_rating"])
        if minimum is None:
            return 400, {"error": stars_message("min_rating")}
        books = [b for rating, b in rated_books() if rating >= minimum]
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * config.PAGE_SIZE
    return 200, [book_json(b) for b in books[start:start + config.PAGE_SIZE]]


def parse_stars(text):
    """The number of stars in a query value, or None when it is not one
    from 1 to config.MAX_STARS."""
    try:
        stars = int(text)
    except (TypeError, ValueError):
        return None
    if 1 <= stars <= config.MAX_STARS:
        return stars
    return None


def stars_message(name):
    return "%s must be a number from 1 to %d" % (name, config.MAX_STARS)


def rate_book(body, query):
    body = body or {}
    stars = body.get("stars")
    # A JSON number only: a string or a fraction is not a whole number.
    if type(stars) is not int or not 1 <= stars <= config.MAX_STARS:
        return 400, {"error": stars_message("stars")}
    book = models.find_book(body.get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    models.add_rating(book.id, stars)
    return 200, book_json(book)


def top_books(body, query):
    best = sorted(rated_books(), key=lambda pair: (-pair[0], pair[1].id))
    return 200, [book_json(b) for _, b in best[:config.TOP_COUNT]]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(body.get("title"), body.get("author"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def list_members(body, query):
    members = list(models.MEMBERS)
    return 200, [member_json(m) for m in members]


def create_member(body, query):
    body = body or {}
    try:
        member = models.add_member(body.get("name"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, member_json(member)


def list_loans(body, query):
    return 200, [loan_json(l) for l in models.LOANS]


def create_loan(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    if models.find_member(member_id) is None:
        return 404, {"error": "no such member"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    loan = models.lend(book_id, member_id)
    return 201, loan_json(loan)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    loan = models.give_back(book_id)
    answer = loan_json(loan)
    return 200, answer


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("POST", "/books/rate", rate_book),
    ("GET", "/books/top", top_books),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/returns", create_return),
]
