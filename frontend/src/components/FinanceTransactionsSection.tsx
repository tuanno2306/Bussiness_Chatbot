import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Banknote,
  Check,
  Pencil,
  RefreshCw,
  Search,
  ShoppingBag,
  Wallet,
  X,
} from 'lucide-react';
import { authFetch } from '../utils/authStorage';
import { apiUrl } from '../config/api';

interface PersonSalary {
  id: string;
  email: string;
  full_name?: string;
  role: string;
  salary: number;
  is_active: boolean;
}

interface TransactionItem {
  id: string;
  order_code: string;
  customer_name: string;
  customer_email?: string;
  product_name: string;
  product_sku?: string;
  size?: string;
  quantity: number;
  unit_price: number;
  total_amount: number;
  payment_method: string;
  status: string;
  created_at: string;
}

interface TransactionSummary {
  total_orders: number;
  completed_orders: number;
  returned_orders: number;
  total_revenue: number;
}

interface FinanceTransactionsSectionProps {
  refreshSignal?: number;
}

const API_ADMIN = apiUrl('/api/v1/admin');

const formatVND = (value: number) =>
  new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(value || 0);

const STATUS_STYLE: Record<string, string> = {
  completed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  paid: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  shipping: 'bg-sky-50 text-sky-700 border-sky-200',
  pending: 'bg-amber-50 text-amber-700 border-amber-200',
  returned: 'bg-rose-50 text-rose-700 border-rose-200',
  cancelled: 'bg-slate-100 text-slate-600 border-slate-200',
};

export const FinanceTransactionsSection: React.FC<FinanceTransactionsSectionProps> = ({ refreshSignal = 0 }) => {
  const [managers, setManagers] = useState<PersonSalary[]>([]);
  const [staff, setStaff] = useState<PersonSalary[]>([]);
  const [transactions, setTransactions] = useState<TransactionItem[]>([]);
  const [summary, setSummary] = useState<TransactionSummary | null>(null);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [salaryInput, setSalaryInput] = useState<string>('');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [searchingTx, setSearchingTx] = useState(false);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const didMountRef = useRef(false);

  const buildTransactionsUrl = (q: string, status: string) => {
    const params = new URLSearchParams({ limit: '50' });
    if (q.trim()) params.set('q', q.trim());
    if (status && status !== 'all') params.set('status', status);
    return `${API_ADMIN}/transactions?${params.toString()}`;
  };

  const fetchTransactions = useCallback(async (q: string, status: string) => {
    setSearchingTx(true);
    try {
      const txRes = await authFetch(buildTransactionsUrl(q, status));
      if (txRes.ok) {
        const txData = await txRes.json();
        setTransactions(txData.transactions || []);
        setSummary(txData.summary || null);
      }
    } catch (err) {
      console.error('Lỗi tìm kiếm giao dịch:', err);
    } finally {
      setSearchingTx(false);
    }
  }, []);

  const fetchAll = async () => {
    setLoading(true);
    try {
      const [mgrRes, staffRes, txRes] = await Promise.all([
        authFetch(`${API_ADMIN}/managers`),
        authFetch(`${API_ADMIN}/staff`),
        authFetch(buildTransactionsUrl(searchQuery, statusFilter)),
      ]);
      if (mgrRes.ok) setManagers(await mgrRes.json());
      if (staffRes.ok) setStaff(await staffRes.json());
      if (txRes.ok) {
        const txData = await txRes.json();
        setTransactions(txData.transactions || []);
        setSummary(txData.summary || null);
      }
    } catch (err) {
      console.error('Lỗi tải dữ liệu tài chính/giao dịch:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAll();
  }, []);

  useEffect(() => {
    if (refreshSignal > 0) {
      fetchAll();
    }
  }, [refreshSignal]);

  useEffect(() => {
    if (!didMountRef.current) {
      didMountRef.current = true;
      return;
    }
    const timer = setTimeout(() => {
      fetchTransactions(searchQuery, statusFilter);
    }, 250);
    return () => clearTimeout(timer);
  }, [searchQuery, statusFilter, fetchTransactions]);

  const handleSaveSalary = async (person: PersonSalary, isManager: boolean) => {
    const parsed = Number(salaryInput);
    if (Number.isNaN(parsed) || parsed < 0) return;

    const endpoint = isManager
      ? `${API_ADMIN}/managers/${person.id}/salary`
      : `${API_ADMIN}/staff/${person.id}/salary`;

    const res = await authFetch(endpoint, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ salary: parsed }),
    });
    if (res.ok) {
      const data = await res.json();
      setNotice(data.message);
      setEditingId(null);
      await fetchAll();
    }
  };

  const handleClearSearch = () => {
    setSearchQuery('');
    setStatusFilter('all');
  };

  const totalManagerSalary = managers.reduce((acc, m) => acc + Number(m.salary || 0), 0);
  const totalStaffSalary = staff.reduce((acc, s) => acc + Number(s.salary || 0), 0);

  return (
    <div className="space-y-6">
      {/* Payroll Section: Manager & Staff Salaries */}
      <div className="bg-white border border-slate-200/90 rounded-2xl p-5 sm:p-6 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-slate-100">
          <div>
            <div className="flex items-center gap-2">
              <div className="w-7 h-7 rounded-lg bg-amber-50 text-amber-600 flex items-center justify-center">
                <Wallet className="w-4 h-4" />
              </div>
              <h2 className="text-sm font-bold text-slate-900 tracking-tight">
                Quản Lý Lương (Quản Lý &amp; Nhân Viên Tư Vấn)
              </h2>
            </div>
            <p className="text-xs text-slate-500 mt-1">
              Tổng quỹ lương tháng: <span className="font-bold text-slate-800">{formatVND(totalManagerSalary + totalStaffSalary)}</span>
              {' '}(Quản lý: {formatVND(totalManagerSalary)} • Nhân viên: {formatVND(totalStaffSalary)})
            </p>
          </div>
          <button
            onClick={fetchAll}
            disabled={loading}
            className="px-3 py-2 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 text-xs font-semibold text-slate-700 flex items-center gap-1.5 transition cursor-pointer self-start sm:self-auto"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Làm mới</span>
          </button>
        </div>

        {notice && (
          <div className="mt-3 p-2.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-medium flex items-center gap-2">
            <Check className="w-4 h-4 shrink-0" />
            <span>{notice}</span>
          </div>
        )}

        <div className="overflow-x-auto mt-4">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider font-bold border-b border-slate-100">
              <tr>
                <th className="py-2.5 px-4">Họ tên / Email</th>
                <th className="py-2.5 px-4">Vai trò</th>
                <th className="py-2.5 px-4">Mức lương tháng</th>
                <th className="py-2.5 px-4 text-right">Cập nhật</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {[...managers.map((m) => ({ ...m, _isManager: true })), ...staff.map((s) => ({ ...s, _isManager: false }))].map((p) => (
                <tr key={p.id} className="hover:bg-slate-50/70">
                  <td className="py-3 px-4">
                    <div className="font-bold text-slate-900">{p.full_name || p.email}</div>
                    <div className="text-[11px] font-mono text-slate-500">{p.email}</div>
                  </td>
                  <td className="py-3 px-4">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                        p._isManager
                          ? 'bg-indigo-50 text-indigo-700 border-indigo-200'
                          : 'bg-slate-100 text-slate-700 border-slate-200'
                      }`}
                    >
                      {p._isManager ? 'Quản lý (Admin)' : 'Nhân viên CSKH'}
                    </span>
                  </td>
                  <td className="py-3 px-4 font-mono font-bold text-slate-900">
                    {editingId === p.id ? (
                      <input
                        type="number"
                        value={salaryInput}
                        onChange={(e) => setSalaryInput(e.target.value)}
                        className="w-36 px-2.5 py-1 rounded-lg border border-indigo-300 text-xs font-mono focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
                      />
                    ) : (
                      formatVND(p.salary)
                    )}
                  </td>
                  <td className="py-3 px-4 text-right">
                    {editingId === p.id ? (
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          onClick={() => handleSaveSalary(p, p._isManager)}
                          className="px-2.5 py-1 rounded-lg bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700 cursor-pointer"
                        >
                          Lưu
                        </button>
                        <button
                          onClick={() => setEditingId(null)}
                          className="px-2 py-1 rounded-lg bg-slate-100 text-slate-600 text-xs font-semibold hover:bg-slate-200 cursor-pointer"
                        >
                          Hủy
                        </button>
                      </div>
                    ) : (
                      <button
                        onClick={() => {
                          setEditingId(p.id);
                          setSalaryInput(String(p.salary || 0));
                        }}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-50 hover:bg-indigo-50 text-slate-600 hover:text-indigo-700 border border-slate-200 text-xs font-semibold cursor-pointer"
                      >
                        <Pencil className="w-3 h-3" />
                        <span>Sửa lương</span>
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Demo Sales Transactions Section */}
      <div className="bg-white border border-slate-200/90 rounded-2xl p-5 sm:p-6 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-slate-100">
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <div className="w-7 h-7 rounded-lg bg-indigo-50 text-indigo-600 flex items-center justify-center">
                <ShoppingBag className="w-4 h-4" />
              </div>
              <h2 className="text-sm font-bold text-slate-900 tracking-tight">
                Giao Dịch Mua Bán Với Khách Hàng
              </h2>
              {summary && (
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                  <Banknote className="w-3 h-3" />
                  Doanh thu: {formatVND(summary.total_revenue)} ({summary.total_orders} đơn)
                </span>
              )}
            </div>
            <p className="text-xs text-slate-500 mt-1">
              Danh sách đơn hàng gắn với khách hàng &amp; sản phẩm NovaSport để theo dõi doanh thu và tra cứu nhanh.
            </p>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              fetchTransactions(searchQuery, statusFilter);
            }}
            className="flex flex-wrap items-center gap-2 self-start sm:self-auto w-full sm:w-auto"
          >
            <div className="relative flex-1 sm:w-72">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Tìm mã đơn, khách hàng, sản phẩm..."
                aria-label="Tìm kiếm giao dịch"
                className="w-full pl-8 pr-8 py-2 rounded-xl bg-slate-50 hover:bg-white focus:bg-white border border-slate-200 text-xs text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/25 focus:border-indigo-400 transition"
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => setSearchQuery('')}
                  aria-label="Xóa từ khóa tìm kiếm"
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>

            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              aria-label="Lọc trạng thái giao dịch"
              className="px-3 py-2 rounded-xl bg-slate-50 hover:bg-white border border-slate-200 text-xs font-semibold text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500/25 focus:border-indigo-400 cursor-pointer"
            >
              <option value="all">Tất cả trạng thái</option>
              <option value="completed">Completed</option>
              <option value="paid">Paid</option>
              <option value="shipping">Shipping</option>
              <option value="pending">Pending</option>
              <option value="returned">Returned</option>
              <option value="cancelled">Cancelled</option>
            </select>

            <button
              type="submit"
              disabled={searchingTx}
              className="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold shadow-sm flex items-center gap-1.5 transition cursor-pointer disabled:opacity-50"
            >
              <Search className={`w-3.5 h-3.5 ${searchingTx ? 'animate-pulse' : ''}`} />
              <span>{searchingTx ? 'Đang tìm...' : 'Tìm kiếm'}</span>
            </button>
          </form>
        </div>

        <div className="overflow-x-auto mt-4">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider font-bold border-b border-slate-100">
              <tr>
                <th className="py-2.5 px-4">Mã Đơn</th>
                <th className="py-2.5 px-4">Khách Hàng</th>
                <th className="py-2.5 px-4">Sản Phẩm</th>
                <th className="py-2.5 px-4">Thanh Toán</th>
                <th className="py-2.5 px-4">Tổng Tiền</th>
                <th className="py-2.5 px-4">Trạng Thái</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {transactions.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-8 px-4 text-center text-slate-500">
                    <div>
                      {searchingTx
                        ? 'Đang tìm kiếm giao dịch...'
                        : 'Không tìm thấy giao dịch nào phù hợp.'}
                    </div>
                    {(searchQuery || statusFilter !== 'all') && !searchingTx && (
                      <button
                        type="button"
                        onClick={handleClearSearch}
                        className="mt-2 px-3 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold cursor-pointer"
                      >
                        Xóa bộ lọc
                      </button>
                    )}
                  </td>
                </tr>
              ) : (
                transactions.map((t) => (
                  <tr key={t.id} className="hover:bg-slate-50/70">
                    <td className="py-2.5 px-4 font-mono font-bold text-indigo-700">#{t.order_code}</td>
                    <td className="py-2.5 px-4">
                      <div className="font-semibold text-slate-900">{t.customer_name}</div>
                      <div className="text-[10px] font-mono text-slate-400">{t.customer_email || 'Khách vãng lai'}</div>
                    </td>
                    <td className="py-2.5 px-4">
                      <div className="font-medium text-slate-800">{t.product_name}</div>
                      <div className="text-[10px] font-mono text-slate-500">
                        {t.product_sku} • Size {t.size || '-'} • SL: {t.quantity}
                      </div>
                    </td>
                    <td className="py-2.5 px-4 text-slate-600">{t.payment_method}</td>
                    <td className="py-2.5 px-4 font-mono font-bold text-slate-900">{formatVND(t.total_amount)}</td>
                    <td className="py-2.5 px-4">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-bold border uppercase ${
                          STATUS_STYLE[t.status] || STATUS_STYLE.pending
                        }`}
                      >
                        {t.status}
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
