"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from datetime import date

from shelf import config, models


def rate_book(body, query):
    body = body or {}
    try:
        book = models.rate_book(body.get("id"), body.get("stars"))
    except ValueError as err:
        return 400, {"error": str(err)}
    except LookupError as err:
        return 404, {"error": str(err)}
    return 200, book_json(book)


def top_books(body, query):
    rated = [b for b in models.BOOKS if models.average_rating(b.id) is not None]
    rated.sort(key=lambda b: (-models.average_rating(b.id), b.id))
    return 200, [book_json(b) for b in rated[:config.TOP_COUNT]]


def book_json(book):
    return {
        "rating": models.average_rating(book.id),
        "ratings": models.rating_count(book.id),
        "id": book.id,
        "available": not models.is_out(book.id),
        "title": book.title,
        "author": book.author,
        "isbn": book.isbn,
        "damage": book.damage,
    }


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
        "email": member.email,
        "suspended": member.suspended,
        "loans": models.count_loans(member.id),
    }


def loan_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
        "lent": loan.lent.isoformat(),
        "due": loan.due.isoformat(),
        "renewals": loan.renewals,
    }


def parse_stars(text):
    """A whole number from 1 to MAX_STARS, or None."""
    try:
        stars = int(text)
    except (TypeError, ValueError):
        return None
    return stars if 1 <= stars <= config.MAX_STARS else None


def list_books(body, query):
    if "per_page" in query:
        try:
            per_page = int(query["per_page"])
        except ValueError:
            per_page = 0
        if not 1 <= per_page <= config.MAX_PAGE_SIZE:
            message = "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE
            return 400, {"error": message}
    else:
        per_page = config.PAGE_SIZE
    try:
        books = models.find_books(query.get("q"), query.get("sort"), query.get("available"))
    except ValueError as err:
        return 400, {"error": str(err)}
    if "min_rating" in query:
        min_rating = parse_stars(query["min_rating"])
        if min_rating is None:
            return 400, {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        books = [b for b in books
                 if models.average_rating(b.id) is not None
                 and models.average_rating(b.id) >= min_rating]
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * per_page
    return 200, [book_json(b) for b in books[start:start + per_page]]


def list_authors(body, query):
    return 200, [{"author": name, "books": count} for name, count in models.authors()]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(body.get("title"), body.get("author"), body.get("isbn"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def find_book_by_isbn(body, query):
    book = models.find_isbn(query.get("isbn", ""))
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def list_members(body, query):
    members = list(models.MEMBERS)
    if "email" in query:
        email = query["email"].strip().lower()
        members = [m for m in members if m.email == email]
    if query.get("suspended") == "yes":
        members = [m for m in members if m.suspended]
    return 200, [member_json(m) for m in members]


def create_member(body, query):
    body = body or {}
    try:
        member = models.add_member(body.get("name"), body.get("email"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, member_json(member)


def update_member_email(body, query):
    body = body or {}
    member = models.find_member(body.get("id"))
    if member is None:
        return 404, {"error": "no such member"}
    try:
        models.set_member_email(member, body.get("email"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, member_json(member)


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
    try:
        on = models.parse_date(body["on"]) if body.get("on") is not None else None
    except ValueError as err:
        return 400, {"error": str(err)}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    if models.find_book(book_id).damage is not None:
        return 409, {"error": "the book is damaged"}
    member = models.find_member(member_id)
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.count_loans(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id, on)
    return 201, loan_json(loan)


def suspend_member(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    flag = body.get("suspended")
    suspended = True if flag is None else bool(flag)
    member = models.suspend_member(member_id, suspended)
    if member is None:
        return 404, {"error": "no such member"}
    return 200, member_json(member)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    damage = body.get("damage")
    if damage is not None:
        damage = str(damage).strip()
        if not 1 <= len(damage) <= config.MAX_DAMAGE_LENGTH:
            return 400, {"error": "damage must be a short text"}
    loan = models.give_back(book_id)
    book = models.find_book(book_id)
    book.damage = damage
    answer = loan_json(loan)
    return 200, answer


def list_damaged(body, query):
    return 200, [book_json(b) for b in models.BOOKS if b.damage is not None]


def repair_book(body, query):
    book_id = (body or {}).get("id")
    book = models.find_book(book_id)
    if book is None:
        return 404, {"error": "no such book"}
    if book.damage is None:
        return 409, {"error": "the book is not damaged"}
    book.damage = None
    return 200, book_json(book)


def create_renewal(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    try:
        loan = models.renew(book_id)
    except models.NotOut as err:
        return 404, {"error": str(err)}
    except models.NoRenewalsLeft as err:
        return 409, {"error": str(err)}
    return 200, loan_json(loan)


def list_overdue(body, query):
    try:
        on = models.parse_date(query["on"]) if "on" in query else date.today()
    except ValueError as err:
        return 400, {"error": str(err)}
    answer = []
    for loan, days_late in models.overdue(on):
        answer.append(dict(loan_json(loan), days_late=days_late))
    return 200, answer


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("GET", "/books/top", top_books),
    ("POST", "/books/rate", rate_book),
    ("POST", "/books", create_book),
    ("GET", "/isbn", find_book_by_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", update_member_email),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/loans/renew", create_renewal),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/returns", create_return),
    ("GET", "/books/damaged", list_damaged),
    ("POST", "/books/repair", repair_book),
    ("GET", "/authors", list_authors),
    ("POST", "/members/suspend", suspend_member),
]
