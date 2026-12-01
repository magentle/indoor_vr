import { useState } from 'react';
import { Lock, Mail, User, X } from 'lucide-react';
import { login, register } from '../api/platform';
import useStore from '../store/useStore';

export default function AuthModal() {
  const open = useStore((state) => state.isAuthModalOpen);
  const setOpen = useStore((state) => state.setAuthModalOpen);
  const loginSuccess = useStore((state) => state.loginSuccess);
  const [loginMode, setLoginMode] = useState(true);
  const [identifier, setIdentifier] = useState('');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  if (!open) return null;

  function changeMode(nextLoginMode: boolean) {
    setLoginMode(nextLoginMode);
    setError('');
    setPassword('');
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError('');
    try {
      const response = loginMode
        ? await login(identifier, password)
        : await register(username, email, password);
      loginSuccess(response.token, response.user);
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : '请求失败';
      setError(
        message === 'Invalid identifier or password'
          ? '用户名、邮箱或密码不正确'
          : message,
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/45 backdrop-blur-sm">
      <div
        role="dialog"
        aria-modal="true"
        aria-label="账户登录与注册"
        className="planner-auth__panel relative w-[420px] max-w-[calc(100vw-32px)] rounded-2xl bg-white shadow-2xl"
      >
        <button
          aria-label="关闭登录窗口"
          className="planner-auth__close absolute right-4 top-4 text-gray-400 hover:text-black"
          onClick={() => setOpen(false)}
        >
          <X size={20} />
        </button>
        <div className="planner-auth__tabs flex border-b text-center font-bold">
          <button
            disabled={loading}
            className={`planner-auth__tab flex-1 py-4 ${loginMode ? '' : 'text-gray-400'}`}
            onClick={() => changeMode(true)}
          >
            登录
          </button>
          <button
            disabled={loading}
            className={`planner-auth__tab flex-1 py-4 ${!loginMode ? '' : 'text-gray-400'}`}
            onClick={() => changeMode(false)}
          >
            注册
          </button>
        </div>
        <form className="flex flex-col gap-4 p-8" onSubmit={submit}>
          <div>
            <h2 className="text-2xl font-black">
              {loginMode ? '进入协作空间' : '创建账户'}
            </h2>
            <p className="mt-1 text-sm text-gray-500">
              登录后可查看并加入所有公共房间。
            </p>
          </div>
          {loginMode ? (
            <Field
              icon={<User size={18} />}
              value={identifier}
              onChange={setIdentifier}
              placeholder="用户名或邮箱"
            />
          ) : (
            <>
              <Field
                icon={<User size={18} />}
                value={username}
                onChange={setUsername}
                placeholder="用户名"
              />
              <Field
                icon={<Mail size={18} />}
                value={email}
                onChange={setEmail}
                placeholder="邮箱"
                type="email"
              />
            </>
          )}
          <Field
            icon={<Lock size={18} />}
            value={password}
            onChange={setPassword}
            placeholder="密码（至少 6 位）"
            type="password"
          />
          {error && (
            <div className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </div>
          )}
          <button
            disabled={loading}
            className="planner-auth__submit mt-2 rounded-xl bg-black py-3 font-bold text-white disabled:bg-gray-400"
          >
            {loading ? '请稍候…' : loginMode ? '登录' : '注册并登录'}
          </button>
        </form>
      </div>
    </div>
  );
}

function Field({
  icon,
  value,
  onChange,
  placeholder,
  type = 'text',
}: {
  icon: React.ReactNode;
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
  type?: string;
}) {
  return (
    <label className="planner-auth__field relative block">
      <span className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400">
        {icon}
      </span>
      <input
        required
        type={type}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        className="w-full rounded-lg border border-gray-200 bg-gray-50 py-3 pl-10 pr-3 outline-none focus:border-black focus:bg-white"
      />
    </label>
  );
}
