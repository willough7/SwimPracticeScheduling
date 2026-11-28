import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, changeAdminPassword, createAdmin, deleteAdmin, errorMessage, getAdmins } from '../api'

type AccountFormProps = {
  askUsername: boolean // the Add form asks for one, the Change password form doesn't
  submitLabel: string
  busy: boolean
  // Resolves to true if it worked, so the form knows to clear itself
  onSubmit: (username: string, password: string) => Promise<boolean>
}

// A password typed twice, like the command-line tool, so a typo can't lock someone out.
function AccountForm({ askUsername, submitLabel, busy, onSubmit }: AccountFormProps) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [repeat, setRepeat] = useState('')
  const [mismatch, setMismatch] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (password !== repeat) {
      setMismatch(true)
      return
    }
    setMismatch(false)
    if (await onSubmit(username, password)) {
      setUsername('')
      setPassword('')
      setRepeat('')
    }
  }

  return (
    <form className="form admin-form" onSubmit={handleSubmit}>
      {askUsername && (
        <label>
          Username
          <input
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            autoComplete="off"
            required
          />
        </label>
      )}
      <div className="form-row">
        <label>
          {askUsername ? 'Password' : 'New password'}
          {/* "new-password" stops the browser filling in your own saved login */}
          <input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="new-password"
            required
          />
        </label>
        <label>
          Repeat password
          <input
            type="password"
            value={repeat}
            onChange={(event) => setRepeat(event.target.value)}
            autoComplete="new-password"
            required
          />
        </label>
      </div>
      {mismatch && <p className="form-error">The passwords don't match.</p>}
      <div className="form-actions">
        <button type="submit" className="button primary" disabled={busy}>
          {submitLabel}
        </button>
      </div>
    </form>
  )
}

type AdminAccountsProps = {
  currentAdmin: string
  // Called when a request comes back 401, meaning this admin's own login has ended
  onLoginEnded: (err: unknown) => void
}

// The list of admin accounts: change anyone's password, add admins,
// and delete any admin except yourself.
function AdminAccounts({ currentAdmin, onLoginEnded }: AdminAccountsProps) {
  const [admins, setAdmins] = useState<string[] | null>(null) // null until loaded
  // Whose Change password form is open, if anyone's
  const [changingFor, setChangingFor] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)

  useEffect(() => {
    let ignore = false
    async function loadAdmins() {
      try {
        const accounts = await getAdmins()
        if (!ignore) {
          setAdmins(accounts.map((account) => account.username))
        }
      } catch (err) {
        if (!ignore) {
          setError(errorMessage(err))
        }
      }
    }
    loadAdmins()
    return () => {
      ignore = true
    }
  }, [])

  // Runs one change against the backend: disables the buttons while it's in
  // flight, and shows either the success message or the error afterwards.
  async function run(action: () => Promise<void>, successMessage: string): Promise<boolean> {
    setBusy(true)
    setError(null)
    setSuccess(null)
    try {
      await action()
      setSuccess(successMessage)
      return true
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onLoginEnded(err)
      } else {
        setError(errorMessage(err))
      }
      return false
    } finally {
      setBusy(false)
    }
  }

  function handleCreate(username: string, password: string) {
    return run(async () => {
      const created = await createAdmin(username, password)
      setAdmins((current) => [...(current ?? []), created.username].sort())
    }, `Added ${username.trim().toLowerCase()}.`)
  }

  function handleChangePassword(username: string, password: string) {
    return run(async () => {
      await changeAdminPassword(username, password)
      setChangingFor(null)
    }, `Changed ${username}'s password.`)
  }

  function handleDelete(username: string) {
    if (!window.confirm(`Delete the admin account ${username}? They'll be logged out right away.`)) {
      return
    }
    run(async () => {
      await deleteAdmin(username)
      setAdmins((current) => (current ?? []).filter((name) => name !== username))
      setChangingFor((current) => (current === username ? null : current))
    }, `Deleted ${username}.`)
  }

  return (
    <div className="admin-accounts">
      {admins === null && error === null && <p className="form-hint">Loading…</p>}

      {admins !== null && (
        <ul className="admin-list">
          {admins.map((name) => {
            const isYou = name === currentAdmin
            return (
              <li key={name}>
                <div className="admin-row">
                  <span className="admin-name">
                    {name}
                    {isYou && <span className="admin-you"> (you)</span>}
                  </span>
                  <button
                    className="button small"
                    onClick={() => setChangingFor(changingFor === name ? null : name)}
                  >
                    {changingFor === name ? 'Cancel' : 'Change password'}
                  </button>
                  <button
                    className="button small danger"
                    disabled={isYou || busy}
                    title={isYou ? "You can't delete your own account" : undefined}
                    onClick={() => handleDelete(name)}
                  >
                    Delete
                  </button>
                </div>
                {changingFor === name && (
                  <AccountForm
                    askUsername={false}
                    submitLabel="Save password"
                    busy={busy}
                    onSubmit={(_username, password) => handleChangePassword(name, password)}
                  />
                )}
              </li>
            )
          })}
        </ul>
      )}

      {error && <p className="form-error admin-message">{error}</p>}
      {success && <p className="form-success admin-message">{success}</p>}

      <h3 className="admin-heading">Add an admin</h3>
      <AccountForm
        askUsername={true}
        submitLabel="Add admin"
        busy={busy}
        onSubmit={handleCreate}
      />
    </div>
  )
}

export default AdminAccounts
