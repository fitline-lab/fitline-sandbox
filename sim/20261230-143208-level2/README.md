# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /books`: the books, with search, sorting, availability, tags, ratings, damage status, and paging.
- `POST /books`: add a book, with optional ISBN and tags.
- `GET /books/damaged`: list damaged books.
- `POST /books/repair`: repair a damaged book.
- `POST /books/reference`: make a book reference-only or lendable.
- `GET /isbn`: find a book by ISBN.
- `GET /tags`: the tags in use.
- `GET /members`: the members.
- `POST /books/update`: change a book's `title`, `author` or `tags` (give the book `id` and at least one of them).
- `POST /books/remove`: remove a book (not while it is out).
- `GET /books/removed`: the removed books, the latest removed first.
- `POST /members`: add a member.
- `POST /members/email`: set a member email address.
- `POST /members/suspend`: suspend a member (`suspended` false lifts it).
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book.
- `POST /returns`: take a book back.
- `GET /holds?book_id=N`: the queue of holds on a book, oldest first.
- `POST /holds`: wait for a book that is out.
- `POST /holds/cancel`: give up a hold.
- `POST /books/rate`: rate a book, `{"id", "stars"}`, stars from 1 to 5.
- `GET /books/top`: the best rated books.
- `GET /books?min_rating=N`: only the books rated N stars or more.
- `POST /loans/renew`: renew a loan (`{"book_id"}`), `LOAN_DAYS` more days, at most `MAX_RENEWALS` times.
- `GET /loans/overdue?on=DATE`: the loans due before DATE (today by default), each with `days_late`.
- `GET /authors`: the authors, with their number of books.
- `GET /log`: the log, newest first. Query value: `kind` (`books`, `members` or `loans`).
- `POST /log/clear`: empty the log.
- `POST /payments`: pay off money a member owes (`{"member_id", "amount"}`, in cents).
- `GET /fines`: the members who owe money, the most first.
- `GET /history`: the loans made, latest first, at most `HISTORY_LIMIT`. Query values: `member_id`, `book_id` (only the loans of that member or book).
- `GET /stats`: the numbers of books, members, loans out now and returns, and the `POPULAR_COUNT` most lent books.

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. Options: `--sort title|author`, `--available` (only the books not lent).
- `damaged`: list damaged books.
- `repair ID`: repair a book.
- `books`: list the books. Options: `--sort title|author`, `--available` (only the books not lent), `--tag WORD` (only the books with this tag).
- `tags`: list the tags and how many books have each.

- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `remove-book ID`: remove a book (not while it is out).
- `rename-book ID TITLE...`: change a book's title.
- `add-member NAME`: add a member.
- `rate BOOK_ID STARS`: rate a book from 1 to 5 stars.
- `top`: list the best rated books.
- `overdue [DATE]`: list the loans due before DATE (today by default).
- `renew BOOK_ID`: renew a loan, printing its new due day.
- `reference ID`: make a book reference-only.
- `unreference ID`: make a reference book lendable.
- `references`: list reference books.
- `email MEMBER_ID ADDRESS`: set a member email address.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `holds BOOK_ID`: list the holds on a book, oldest first.
- `hold BOOK_ID MEMBER_ID`: wait for a book that is out.
- `log [books|members|loans]`: show the log, newest first.
- `clear-log`: empty the log.
- `fines`: list the members who owe money, the most first.
- `pay MEMBER_ID AMOUNT`: record a payment of AMOUNT cents from a member, printing what is left owed.
- `history MEMBER_ID`: show a member's loans, latest first.
- `stats`: show the numbers of books, members, loans and returns.

## Tests

    python3 -m unittest discover -s tests -t .
