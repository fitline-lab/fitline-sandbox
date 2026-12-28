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
        "isbn": book.isbn,
        "tags": list(book.tags),
    }


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
        "email": member.email,
        "suspended": models.is_suspended(member.id),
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


def list_books(body, query):
    books = list(models.BOOKS)
    if "reference" in query:
        if query["reference"] not in ("yes", "no"):
            return 400, {"error": "reference must be yes or no"}
        wanted = query["reference"] == "yes"
        books = [book for book in books if book.reference == wanted]
    if query.get("tag") is not None:
        books = [book for book in books if query["tag"].lower() in book.tags]
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * config.PAGE_SIZE
    return 200, [book_json(b) for b in books[start:start + config.PAGE_SIZE]]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(body.get("title"), body.get("author"),
                               body.get("isbn"), body.get("tags"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def set_reference(body, query):
    body = body or {}
    book_id = body.get("id")
    if book_id is None:
        return 400, {"error": "id is needed"}
    try:
        book = models.set_reference(book_id, body.get("reference", True))
    except ValueError as err:
        message = str(err)
        status = 404 if message == "no such book" else 409
        return status, {"error": message}
    return 200, book_json(book)

def list_tags(body, query):
    return 200, [{"tag": tag, "books": count} for tag, count in models.tag_counts()]

def list_authors(body, query):
    return 200, [{"author": author, "books": count} for author, count in models.authors()]

def find_by_isbn(body, query):
    book = models.find_isbn(query.get("isbn"))
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def list_members(body, query):
    members = list(models.MEMBERS)
    if "email" in query:
        try:
            email = models.normalize_email(query["email"])
        except (AttributeError, ValueError):
            return 200, []
        members = [m for m in members if m.email == email]
    if query.get("suspended") == "yes":
        members = [m for m in members if models.is_suspended(m.id)]
    return 200, [member_json(m) for m in members]


def create_member(body, query):
    body = body or {}
    if "email" in body and body["email"] is None:
        return 400, {"error": "that is not an email address"}
    try:
        member = models.add_member(body.get("name"), body.get("email"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, member_json(member)


def set_member_email(body, query):
    body = body or {}
    member = models.find_member(body.get("id"))
    if member is None:
        return 404, {"error": "no such member"}
    if "email" not in body:
        return 400, {"error": "that is not an email address"}
    try:
        member = models.set_member_email(member, body["email"])
    except (AttributeError, ValueError) as err:
        return 400, {"error": str(err) or "that is not an email address"}
    return 200, member_json(member)


def list_loans(body, query):
    return 200, [loan_json(l) for l in models.LOANS]


def create_loan(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    lent = None
    if body.get("on") is not None:
        try:
            lent = models.parse_date(body["on"])
        except ValueError as err:
            return 400, {"error": str(err)}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    if models.find_member(member_id) is None:
        return 404, {"error": "no such member"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    if models.find_book(book_id).reference:
        return 409, {"error": "the book stays in the library"}
    if models.is_suspended(member_id):
        return 409, {"error": "the member is suspended"}
    if models.count_loans(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id, lent)
    return 201, loan_json(loan)


def suspend_member(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    suspended = body.get("suspended")
    if suspended is None:
        suspended = True
    member = models.set_suspended(member_id, bool(suspended))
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
    loan = models.give_back(book_id)
    answer = loan_json(loan)
    return 200, answer


def create_renewal(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    try:
        loan = models.renew(book_id)
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, loan_json(loan)


def list_overdue(body, query):
    try:
        on = models.parse_date(query["on"]) if "on" in query else models.today()
    except ValueError as err:
        return 400, {"error": str(err)}
    answer = []
    for loan in models.overdue(on):
        item = loan_json(loan)
        item["days_late"] = (on - loan.due).days
        answer.append(item)
    return 200, answer


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("POST", "/books/reference", set_reference),
    ("GET", "/authors", list_authors),
    ("GET", "/tags", list_tags),
    ("GET", "/isbn", find_by_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", set_member_email),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/loans/renew", create_renewal),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/returns", create_return),
    ("POST", "/members/suspend", suspend_member),
]
