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
        "rating": models.book_rating(book.id),
        "ratings": len(models.stars_of(book.id)),
        "available": not models.is_out(book.id),
        "isbn": book.isbn,
        "damage": book.damage,
        "tags": list(book.tags),
    }


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
        "email": member.email,
        "suspended": member.suspended,
        "loans": models.loans_of(member.id),
        "owes": member.owes,
    }


def loan_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
        "lent": loan.lent,
        "due": loan.due,
        "renewals": loan.renewals,
    }


def page_size(query):
    """The per_page value, or config.PAGE_SIZE. Raise ValueError when it is bad."""
    raw = query.get("per_page")
    if raw is None:
        return config.PAGE_SIZE
    try:
        size = int(raw)
    except ValueError:
        size = 0
    if not 1 <= size <= config.MAX_PAGE_SIZE:
        raise ValueError("per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE)
    return size


def list_books(body, query):
    try:
        books = models.search_books(
            query.get("q"), query.get("sort"), query.get("available"), query.get("tag")
        )
        size = page_size(query)
    except ValueError as err:
        return 400, {"error": str(err)}
    if "min_rating" in query:
        try:
            least = models.whole_number(int(query["min_rating"]), 1, config.MAX_STARS)
        except ValueError:
            least = None
        if least is None:
            return 400, {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        books = [b for b in books if models.book_rating(b.id) is not None
                 and models.book_rating(b.id) >= least]
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * size
    return 200, [book_json(b) for b in books[start:start + size]]


def list_authors(body, query):
    return 200, [{"author": name, "books": count} for name, count in models.author_counts()]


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
    return 200, [book_json(b) for b in models.top_books()]


def log_json(entry):
    return {"number": entry.number, "what": entry.what}


def list_log(body, query):
    try:
        entries = models.log_entries(query.get("kind"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, [log_json(e) for e in entries]


def clear_log(body, query):
    return 200, {"cleared": models.clear_log()}


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(
            body.get("title"), body.get("author"), body.get("isbn"), body.get("tags", [])
        )
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def change_book(body, query):
    body = body or {}
    book = models.find_book(body.get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    changes = {key: body[key] for key in ("title", "author", "tags") if key in body}
    if not changes:
        return 400, {"error": "nothing to change"}
    try:
        models.update_book(book, changes)
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


def remove_book(body, query):
    book = models.find_book((body or {}).get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    if models.is_out(book.id):
        return 409, {"error": "the book is out"}
    return 200, book_json(models.remove_book(book.id))


def list_removed(body, query):
    return 200, [book_json(b) for b in models.REMOVED_BOOKS[:config.KEEP_REMOVED]]


def list_tags(body, query):
    return 200, [{"tag": tag, "books": n} for tag, n in models.tag_counts()]


def find_book_by_isbn(body, query):
    isbn = models.normalize_isbn(query.get("isbn"))
    book = next((b for b in models.BOOKS if b.isbn == isbn), None)
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def list_members(body, query):
    members = list(models.MEMBERS)
    if "email" in query:
        try:
            email = models.normalize_email(query["email"])
        except ValueError:
            members = []
        else:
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


def set_member_email(body, query):
    body = body or {}
    member = models.find_member(body.get("id"))
    if member is None:
        return 404, {"error": "no such member"}
    try:
        models.set_member_email(member, body.get("email"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, member_json(member)


def create_suspend(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    flag = body.get("suspended")
    if flag is None:
        flag = True
    member = models.set_suspended(member_id, flag)
    if member is None:
        return 404, {"error": "no such member"}
    return 200, member_json(member)


def list_loans(body, query):
    return 200, [loan_json(l) for l in models.LOANS]


def create_loan(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    on = body.get("on")
    try:
        if on is not None:
            models.parse_date(on)
    except ValueError as err:
        return 400, {"error": str(err)}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    book = models.find_book(book_id)
    if book.damage is not None:
        return 409, {"error": "the book is damaged"}
    queue = models.holds_on(book_id)
    if queue and queue[0].member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.loans_of(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id, on)
    models.cancel_hold(book_id, member_id)  # the borrower's hold, if any, ends
    return 201, loan_json(loan)


def create_renew(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    try:
        loan = models.renew(book_id)
    except LookupError as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, loan_json(loan)


def list_overdue(body, query):
    try:
        found = models.overdue(query.get("on"))
    except ValueError as err:
        return 400, {"error": str(err)}
    answer = []
    for loan, days_late in found:
        item = loan_json(loan)
        item["days_late"] = days_late
        answer.append(item)
    return 200, answer


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    on = body.get("on")
    try:
        day = models.parse_date(on) if on is not None else models.today()
    except ValueError as err:
        return 400, {"error": str(err)}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    try:
        if body.get("on") is not None:
            models.parse_date(body["on"])
    except ValueError as err:
        return 400, {"error": str(err)}
    damage = body.get("damage")
    if damage is not None:
        damage = damage.strip()
        if not 1 <= len(damage) <= config.MAX_DAMAGE_LENGTH:
            return 400, {"error": "damage must be a short text"}
    loan = models.give_back(book_id, body.get("on"))
    models.find_book(book_id).damage = damage
    fine = models.fine_for(loan.due, day)
    member = models.find_member(loan.member_id)
    if member is not None:
        member.owes += fine
    answer = loan_json(loan)
    answer["fine"] = fine
    queue = models.holds_on(book_id)
    answer["next_member"] = queue[0].member_id if queue else None
    return 200, answer

def list_history(body, query):
    found = list(reversed(models.HISTORY))
    for key in ("member_id", "book_id"):
        if key in query:
            try: value = int(query[key])
            except ValueError: found = []
            else: found = [loan for loan in found if getattr(loan, key) == value]
    return 200, [{"book_id": l.book_id, "member_id": l.member_id, "lent": l.lent, "returned": l.returned} for l in found[:config.HISTORY_LIMIT]]

def get_stats(body, query):
    counts = {}
    for loan in models.HISTORY: counts[loan.book_id] = counts.get(loan.book_id, 0) + 1
    popular = sorted(counts, key=lambda book_id: (-counts[book_id], book_id))
    return 200, {"books": len(models.BOOKS), "members": len(models.MEMBERS), "loans": len(models.LOANS), "returns": sum(l.returned is not None for l in models.HISTORY), "popular": [{"book_id": i, "title": models.find_book(i).title, "loans": counts[i]} for i in popular[:config.POPULAR_COUNT]]}


def list_fines(body, query):
    return 200, [{"member_id": m.id, "name": m.name, "owes": m.owes} for m in models.fines()]


def create_payment(body, query):
    body = body or {}
    member = models.find_member(body.get("member_id"))
    if member is None:
        return 404, {"error": "no such member"}
    try:
        models.pay(member, body.get("amount"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, member_json(member)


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


def hold_json(hold, position):
    return {
        "book_id": hold.book_id,
        "member_id": hold.member_id,
        "position": position,
    }


def list_holds(body, query):
    raw = query.get("book_id")
    if raw is None:
        return 400, {"error": "book_id is needed"}
    try:
        book_id = int(raw)
    except ValueError:
        return 404, {"error": "no such book"}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    queue = models.holds_on(book_id)
    return 200, [hold_json(h, i) for i, h in enumerate(queue, 1)]


def create_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    loan = models.find_loan(book_id)
    if loan is None and not models.holds_on(book_id):
        return 409, {"error": "the book is available"}
    if loan is not None and loan.member_id == member_id:
        return 409, {"error": "the member has the book"}
    if models.find_hold(book_id, member_id) is not None:
        return 409, {"error": "already on hold"}
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.holds_of(member_id) >= config.MAX_HOLDS:
        return 409, {"error": "the member has too many holds"}
    hold = models.add_hold(book_id, member_id)
    position = len(models.holds_on(book_id))
    return 201, hold_json(hold, position)


def cancel_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    hold = models.cancel_hold(book_id, member_id)
    if hold is None:
        return 404, {"error": "no such hold"}
    return 200, {"book_id": hold.book_id, "member_id": hold.member_id}


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("GET", "/books/damaged", list_damaged),
    ("POST", "/books/repair", repair_book),
    ("POST", "/books/update", change_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed),
    ("POST", "/books", create_book),
    ("POST", "/books/rate", rate_book),
    ("GET", "/books/top", top_books),
    ("GET", "/tags", list_tags),
    ("GET", "/authors", list_authors),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("GET", "/isbn", find_book_by_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", set_member_email),
    ("POST", "/members/suspend", create_suspend),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/loans/renew", create_renew),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/returns", create_return),
    ("GET", "/history", list_history),
    ("GET", "/stats", get_stats),
    ("GET", "/fines", list_fines),
    ("POST", "/payments", create_payment),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
]
