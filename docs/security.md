# Login security

What protects an account, and what to do when someone is locked out.

| Protection | What it means |
|---|---|
| Password rule | At least 8 characters, with at least one number and one special character (like `!` or `@`). Checked on the page and again on the server. |
| Hashed passwords | The database never holds the real password, only a scrambled version (scrypt) that cannot be turned back. |
| Two-factor login | Optional for each user. Signing in then needs the password and a 6-digit code from a phone app. |
| Account lock | 5 wrong passwords or codes in a row lock the account for 15 minutes. |
| Automatic sign-out | After 30 minutes without activity. Changing a password signs out all other devices. |
| Browser protections | Other sites cannot show our pages inside theirs, and only scripts from our own server can run. |

Accounts made before the password rule keep working with their old password. The rule applies the
next time the password is changed.

## Turning on two-factor login

1. Install Google Authenticator or Microsoft Authenticator on your phone (both are free).
2. Sign in, open **My account** and click **Turn on two-factor login**.
3. Scan the QR code with the app and type the 6-digit code it shows.
4. Save the 8 backup codes. Each one can replace the phone code once.

The code is made from a shared key and the time, so it works without internet, email or SMS. The
clocks of the phone and the server must be right (within about 30 seconds).

## Someone lost their phone or is locked out

- They can sign in with a backup code.
- An admin can open **Admin**, find the user and click **Turn off two-factor**. **Reset password**
  also removes the 15-minute lock.
- If the admin is the one locked out, run this on the server (it only needs access to the computer):

  ```powershell
  .venv\Scripts\python.exe -c "from cv_agent.cli import main; main()" unlock-user --email admin@example.com
  ```

## Where the code is

- `src/cv_agent/security.py`: password rule and two-factor codes
- `src/cv_agent/accounts.py`: checking passwords, counting wrong attempts, the lock
- `src/cv_agent/api/routes/auth.py`: the sign-in and account pages' API
- `src/cv_agent/ui/js/account.js`: the **My account** page

## Before putting the site on the internet

Serve it over HTTPS. Over plain `http://` on a shared network, others could read passwords as they
are sent. On your own computer (`localhost`) this is not a problem. The two-factor keys are stored
in the database as they are, so keep the database password and its backups private.
