# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, a page at a time. Query: `q=TEXT` (title or author contains TEXT), `sort=title|author`, `available=yes|no`, `per_page=N` (1 to 50), `page=N`, `tag=WORD` (only the books with that tag), `min_rating=N` (only the books rated N or more, N from 1 to 5).
- `POST /books`: add a book. An optional `"tags"` list gives it tags, and an optional `"isbn"` gives it an ISBN.
- `GET /tags`: the tags in use, with how many books have each.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member's email address.
- `POST /members/suspend`: suspend a member, or end the suspension with `"suspended": false`.
- `GET /members?suspended=yes`: only the suspended members.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (`on` is the day lent, today by default).
- `POST /loans/renew`: renew a loan, due 14 days later.
- `GET /loans/overdue`: the overdue loans (`?on=DATE`, today by default).
- `POST /returns`: take a book back. The answer has `next_member`, the first in the queue of holds, or null. `on` is the day of the return (today by default). The answer has `fine`, the late fee in cents (0 when not late), which the member owes.
- `POST /payments`: pay part of a member's fines, as `{"member_id", "amount"}` with the amount in whole cents.
- `GET /fines`: the members who owe fines, the most owed first.
- `GET /history`: the loans made, the latest first, at most `config.HISTORY_LIMIT`. `?member_id=N` and `?book_id=N` give only that member's or that book's loans; `returned` is null while the book is out.
- `GET /stats`: the numbers of books, members, books out now and returns, and `popular`, the books lent most often (`config.POPULAR_COUNT` of them).
- `GET /holds?book_id=N`: the queue of holds on a book, the next first.
- `POST /holds`: wait for a book that is out, as `{"book_id", "member_id"}`.
- `POST /holds/cancel`: give up a hold, as `{"book_id", "member_id"}`.
- `POST /books/reference`: make a book reference-only or lendable.
- `GET /books?reference=yes|no`: list reference or lendable books.
- `GET /authors`: the authors and their number of books.
- `POST /books/rate`: rate a book with `{"id", "stars"}`, stars from 1 to 5.
- `GET /books/top`: the best rated books, the highest first.
- `GET /log`: the log, newest first. `?kind=books`, `?kind=members` or `?kind=loans` gives only that kind.
- `POST /log/clear`: empty the log.
- `POST /books/update`: change a book with `{"id"}` and any of `"title"`, `"author"`, `"tags"`.
- `POST /books/remove`: remove a book with `{"id"}`. A book that is out cannot be removed (409).
- `GET /books/removed`: the removed books, the latest removed first (the newest 10 are kept).

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. Options: `--sort title|author`, `--tag WORD` (only books with that tag), `--available` (only books not lent).
- `search WORDS...`: list the books whose title or author contains the words.
- `authors`: list the authors and their number of books.
- `rate BOOK_ID STARS`: rate a book, stars from 1 to 5.
- `top`: list the best rated books.
- `members`: list the members.
- `loans`: list the books that are out.
- `tags`: list the tags, with how many books have each.
- `add-book TITLE AUTHOR [--tag WORD ...] [--isbn NUMBER]`: add a book. Each `--tag WORD` adds a tag.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `overdue [DATE]`: list the overdue loans (DATE is today by default).
- `renew BOOK_ID`: renew a loan, due 14 days later.
- `reference ID`: make a book stay in the library.
- `unreference ID`: make a book lendable.
- `references`: list the reference books.
- `email MEMBER_ID ADDRESS`: set a member's email address.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `holds BOOK_ID`: list the holds of a book, the next first.
- `hold BOOK_ID MEMBER_ID`: put a member on hold for a book.
- `log [KIND]`: show the log, newest first; KIND is `books`, `members` or `loans`.
- `clear-log`: empty the log.
- `remove-book ID`: remove a book from the shelf. A book that is out cannot be removed.
- `rename-book ID TITLE...`: change the title of a book.
- `fines`: list the members who owe fines, the most owed first.
- `pay MEMBER_ID AMOUNT`: pay part of a member's fines (AMOUNT in whole cents).
- `history MEMBER_ID`: list a member's loans, latest first, as `<lent>  book <id>  returned <day>` or `<lent>  book <id>  still out`.
- `stats`: show the numbers of books, members, loans and returns.

## Tests

    python3 -m unittest discover -s tests -t .
