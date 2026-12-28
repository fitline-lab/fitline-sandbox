# shelf

A small home library: books, members and loans. See `SPEC.md`.

## Run

    python3 -m shelf.server

## HTTP

- `GET /log`: the log, newest first. Query: `kind=books|members|loans`.
- `POST /log/clear`: empty the log.
- `GET /books`: the books, a page at a time. Query: `q=TEXT` (title or author
  contains TEXT), `sort=title|author`, `available=yes|no`, `per_page=N` (1 to 50),
  `tag=WORD` (only the books with that tag, ignoring case), `reference=yes|no`
  (only the reference books, or only the lendable ones).
- `POST /books`: add a book, with optional `isbn` and `tags` (a list of words).
- `POST /books/reference`: make a book reference-only or lendable (`id`, `reference`).
- `POST /books/update`: change a book's `title`, `author` and/or `tags` (`id`, plus any of them).
- `POST /books/remove`: remove a book that is not out (`id`). It is kept in `GET /books/removed`, the latest removed first, for `KEEP_REMOVED` books.
- `GET /books/removed`: the removed books, the latest removed first.
- `GET /tags`: the tags in use, with the number of books that have each.
- `GET /authors`: each author and the number of books by them.
- `GET /isbn`: find a book by ISBN.
- `GET /members`: the members.
- `POST /members`: add a member.
- `POST /members/email`: set a member email address.
- `GET /loans`: the books that are out.
- `POST /loans`: lend a book (`on` is the day lent, today by default).
- `POST /loans/renew`: move a loan's due day later (`book_id`).
- `GET /loans/overdue`: the overdue loans, `?on=DATE` (today by default).
- `POST /returns`: take a book back (`on` is the day returned, today by default; answers the `fine` for a late return).
- `GET /history`: list loan history, optionally filtered by member or book.
- `GET /stats`: show library loan statistics and popular books.
- `POST /members/suspend`: suspend a member (`suspended` false ends it).
- `GET /fines`: the members who owe money, the most first.
- `POST /payments`: pay off part of a member's fine (`member_id`, `amount` in cents).
- `GET /holds?book_id=N`: the queue of holds on a book, the oldest first.
- `POST /holds`: wait for a book that is out (`book_id`, `member_id`).
- `POST /holds/cancel`: give up a hold (`book_id`, `member_id`).

## Commands

Run `python3 -m shelf.cli <command>`.

- `books`: list the books. Options: `--sort title|author`, `--available`, `--tag WORD`.
- `search WORDS...`: find the books whose title or author contains the words.
- `authors`: list the authors and their number of books.
- `tag-books --tag WORD`: list the books with a tag.
- `members`: list the members.
- `loans`: list the books that are out.
- `add-book TITLE AUTHOR [--isbn NUMBER]`: add a book.
- `isbn NUMBER`: find a book by ISBN.
- `add-member NAME`: add a member.
- `reference ID`: make a book reference-only.
- `unreference ID`: make a book lendable.
- `remove-book ID`: remove a book that is not out.
- `rename-book ID TITLE...`: change a book's title.
- `references`: list the reference books.
- `overdue [DATE]`: list the overdue loans (today by default).
- `renew BOOK_ID`: move a loan's due day later.
- `history MEMBER_ID`: list a member's loan history.
- `stats`: show library loan statistics.
- `add-member NAME [--email ADDRESS]`: add a member.
- `email MEMBER_ID ADDRESS`: set a member email address.
- `suspend ID`: suspend a member.
- `unsuspend ID`: let a suspended member borrow again.
- `suspended`: list the suspended members.
- `fines`: list the members who owe money, the most first.
- `pay MEMBER_ID AMOUNT`: pay off part of a member's fine (amount in cents).
- `log [books|members|loans]`: show the log, newest first.
- `clear-log`: empty the log.
- `holds BOOK_ID`: list the holds on a book, the next one first.
- `hold BOOK_ID MEMBER_ID`: wait for a book that is out.

## Tests

    python3 -m unittest discover -s tests -t .
