// The password rule. The server checks the same rule again (security.py).
export const PASSWORD_RULE = "At least 8 characters, with a number and a special character (like ! ? @ #).";

export function passwordIsStrong(password) {
  const hasNumber = /\p{Nd}/u.test(password);
  const hasSpecial = /[^\p{L}\p{N}\s]/u.test(password);
  return [...password].length >= 8 && hasNumber && hasSpecial;
}
