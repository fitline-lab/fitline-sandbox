# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time.
- `POST /books`: add a book.
- `GET /members`: the members.
- `POST /members`: add a member.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.
- `POST /members/suspend`: suspend a member, or end it; `GET /members?suspended=yes`.
- `POST /members/email`: set a member's email address; `GET /members?email=` finds one.
- `GET /tags`: the tags and how many books have each; `GET /books?tag=` filters.
- `POST /books/rate`, `GET /books/top`: rate books; `GET /books?min_rating=` filters.
- `GET /isbn`: the book with an ISBN.
- `GET /loans/overdue`: the late loans.
- `POST /loans/renew`: give a loan more time.
- `POST /books/reference`: keep a book in the library; `GET /books?reference=` filters.
- `GET /authors`: the authors; `GET /books` takes `q`, `sort`, `available` and `per_page`.
- `GET /log`, `POST /log/clear`: the library's log.
- `GET /books/damaged`, `POST /books/repair`: the damaged books, and their repair.
- `POST /holds`, `GET /holds`, `POST /holds/cancel`: wait for a book that is out.
- `POST /books/update`, `POST /books/remove`, `GET /books/removed`: change and remove books.
- `GET /history`: the loans, also ended ones.
- `GET /stats`: the library's numbers.
- `GET /fines`: who owes money.
- `POST /payments`: pay a fine.
- `GET /fines`: who owes money.
- `POST /payments`: pay a fine.
- `POST /books/update`, `POST /books/remove`, `GET /books/removed`: change and remove books.
- `GET /history`: the loans, also ended ones.
- `GET /stats`: the library's numbers.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR`: add a book.
- `add-member NAME`: add a member.
- `suspend ID`, `unsuspend ID`: stop and allow borrowing.
- `suspended`: list the suspended members.
- `email MEMBER_ID ADDRESS`: set a member's email address.
- `tags`: list the tags.
- `rate BOOK_ID STARS`: rate a book.
- `top`: list the best rated books.
- `isbn NUMBER`: find a book by its ISBN.
- `overdue [DATE]`: list the late loans.
- `renew BOOK_ID`: give a loan more time.
- `reference ID`, `unreference ID`: keep a book in the library, or not.
- `references`: list the books that stay in the library.
- `search WORDS`: find books.
- `authors`: list the authors.
- `log [KIND]`: what happened.
- `clear-log`: empty the log.
- `damaged`: list the damaged books.
- `repair ID`: mark a book as repaired.
- `holds BOOK_ID`: list who waits.
- `hold BOOK_ID MEMBER_ID`: wait for a book.
- `fines`: list who owes fines.
- `pay MEMBER_ID AMOUNT`: pay a fine.
- `remove-book ID`: remove a book.
- `rename-book ID TITLE`: rename a book.
- `history MEMBER_ID`: what a member had.
- `stats`: count the library.
- `fines`: list who owes fines.
- `pay MEMBER_ID AMOUNT`: pay a fine.

## Tests

    python3 -m unittest discover -s tests -t .
