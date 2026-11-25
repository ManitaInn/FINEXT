// Password rules for new accounts. Keep in sync with backend/app/password_policy.py.

export const PASSWORD_MIN_LENGTH = 12;
export const PASSWORD_MAX_LENGTH = 128;

const COMMON_PASSWORDS = new Set([
  "password123!",
  "password1234!",
  "p@ssword1234",
  "p@ssw0rd1234",
  "passw0rd123!",
  "qwerty123456!",
  "qwerty@123456",
  "welcome@1234",
  "welcome1234!",
  "admin@123456",
  "letmein12345!",
  "iloveyou123!",
  "abc@12345678",
  "abcd@1234567",
  "changeme123!",
  "finext@12345",
  "finext123456!",
]);

export interface PasswordRule {
  label: string;
  met: boolean;
}

export function checkPassword(password: string, email: string): PasswordRule[] {
  const localPart = email.split("@")[0].trim().toLowerCase();
  const lower = password.toLowerCase();
  return [
    { label: `At least ${PASSWORD_MIN_LENGTH} characters`, met: password.length >= PASSWORD_MIN_LENGTH },
    { label: "An uppercase letter", met: /\p{Lu}/u.test(password) },
    { label: "A lowercase letter", met: /\p{Ll}/u.test(password) },
    { label: "A number", met: /\p{Nd}/u.test(password) },
    { label: "A symbol, such as ! @ # or -", met: /[^\p{L}\p{N}\s]/u.test(password) },
    { label: "No space at the start or end", met: password === password.trim() },
    { label: "Doesn't contain your email address", met: localPart.length < 3 || !lower.includes(localPart) },
    { label: "Not a common password", met: !COMMON_PASSWORDS.has(lower) },
  ];
}
