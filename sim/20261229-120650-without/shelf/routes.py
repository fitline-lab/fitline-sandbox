"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models


def book_json(book):
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "reference": book.reference,
        "available": not models.is_out(book.id),
        "tags": list(book.tags),
        "isbn": book.isbn,
    }


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
        "email": member.email,
        "suspended": member.suspended,
        "loans": models.loans_of(member.id),
    }


def loan_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
    }


def page_size(query):
    """The per_page value, or config.PAGE_SIZE. Raises ValueError when out of range."""
    text = query.get("per_page")
    if text is None:
        return config.PAGE_SIZE
    try:
        size = int(text)
    except ValueError:
        size = 0
    if not 1 <= size <= config.MAX_PAGE_SIZE:
        raise ValueError("per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE)
    return size


def list_books(body, query):
    try:
        books = models.search_books(query.get("q"), query.get("sort"), query.get("available"))
        size = page_size(query)
    except ValueError as err:
        return 400, {"error": str(err)}
    reference = query.get("reference")
    if reference not in (None, "yes", "no"):
        return 400, {"error": "reference must be yes or no"}
    if reference == "yes":
        books = [book for book in books if book.reference]
    elif reference == "no":
        books = [book for book in books if not book.reference]
    if "tag" in query:
        tag = query["tag"].strip().lower()
        books = [b for b in books if tag in b.tags]
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * size
    return 200, [book_json(b) for b in books[start:start + size]]


def list_authors(body, query):
    return 200, [{"author": author, "books": count} for author, count in models.authors()]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(
            body.get("title"), body.get("author"), body.get("isbn"),
            tags=body.get("tags"),
        )
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def list_tags(body, query):
    return 200, [{"tag": tag, "books": count} for tag, count in models.tag_counts()]


def find_isbn(body, query):
    book = models.find_book_by_isbn(query.get("isbn", ""))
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


def suspend_member(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    suspended = body.get("suspended")
    if suspended is None:
        suspended = True
    member = models.set_suspended(member_id, suspended)
    if member is None:
        return 404, {"error": "no such member"}
    return 200, member_json(member)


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
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    if models.find_book(book_id).reference:
        return 409, {"error": "the book stays in the library"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.loans_of(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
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


def set_book_reference(body, query):
    body = body or {}
    book_id = body.get("id")
    if book_id is None:
        return 400, {"error": "id is needed"}
    book = models.find_book(book_id)
    if book is None:
        return 404, {"error": "no such book"}
    try:
        models.set_reference(book, body.get("reference", True))
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, book_json(book)


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("GET", "/authors", list_authors),
    ("POST", "/books/reference", set_book_reference),
    ("GET", "/tags", list_tags),
    ("GET", "/isbn", find_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", update_member_email),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/returns", create_return),
]
