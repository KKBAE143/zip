import React from 'react';
import { NavLink, useMatch, useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import {
  LayoutGrid,
  FileText,
  LogOut,
  Layers,
  FileUp,
  Download,
  BookOpen,
  ClipboardCheck,
  Library,
  Wrench,
} from 'lucide-react';

export default function Sidebar() {
  const { user, logOut } = useAuth();
  const navigate = useNavigate();
  const onWorkspace = useMatch('/workspace/:id');
  const onAssembly = useMatch('/assembly/:id');
  const onPublishing = useMatch('/publishing/:id');

  const navItems = [
    { icon: LayoutGrid, path: '/', label: 'Dashboard', end: true },
    { icon: FileUp, path: '/upload', label: 'Upload', end: true },
    { icon: FileText, path: '/documents', label: 'Documents', end: false },
    { icon: Download, path: '/merge', label: 'Merge', end: true },
    { icon: ClipboardCheck, path: '/review', label: 'Review Queue', end: true },
  ];

  const goToWorkspace = () => {
    const lastId = localStorage.getItem('lastWorkspaceDocId');
    if (lastId) {
      navigate(`/workspace/${lastId}`);
    } else {
      navigate('/documents');
    }
  };

  const goToAssembly = () => {
    const lastId = localStorage.getItem('lastWorkspaceDocId');
    if (lastId) {
      navigate(`/assembly/${lastId}`);
    } else {
      navigate('/documents');
    }
  };

  const goToPublishing = () => {
    const lastId = localStorage.getItem('lastWorkspaceDocId');
    if (lastId) {
      navigate(`/publishing/${lastId}`);
    } else {
      navigate('/documents');
    }
  };

  return (
    <>
      {/* Desktop Sidebar */}
      <aside className="hidden md:flex w-20 bg-white rounded-full flex-col items-center py-6 shadow-sm justify-between shrink-0 h-[calc(100vh-48px)] sticky top-6">
        <div className="flex flex-col items-center gap-8 w-full">
          <div className="w-10 h-10 rounded-full bg-[#6A8776] text-white flex items-center justify-center font-bold text-xl shadow-md">
            <Layers size={20} />
          </div>
          <nav className="flex flex-col gap-4 w-full items-center overflow-y-auto no-scrollbar">
            {navItems.map((item, index) => (
              <NavLink
                key={index}
                to={item.path}
                end={item.end}
                className={({ isActive }) =>
                  `w-12 h-12 rounded-full flex items-center justify-center transition-all duration-200 ${
                    isActive
                      ? 'bg-[#222222] text-white shadow-md'
                      : 'text-[#888888] hover:bg-gray-100'
                  }`
                }
                title={item.label}
              >
                <item.icon size={20} />
              </NavLink>
            ))}
            <button
              onClick={goToWorkspace}
              className={`w-12 h-12 rounded-full flex items-center justify-center transition-all duration-200 ${
                onWorkspace
                  ? 'bg-[#222222] text-white shadow-md'
                  : 'text-[#888888] hover:bg-gray-100'
              }`}
              title="Workspace"
            >
              <BookOpen size={20} />
            </button>
            <button
              onClick={goToAssembly}
              className={`w-12 h-12 rounded-full flex items-center justify-center transition-all duration-200 ${
                onAssembly
                  ? 'bg-[#222222] text-white shadow-md'
                  : 'text-[#888888] hover:bg-gray-100'
              }`}
              title="Assembly"
            >
              <Library size={20} />
            </button>
            <button
              onClick={goToPublishing}
              className={`w-12 h-12 rounded-full flex items-center justify-center transition-all duration-200 ${
                onPublishing
                  ? 'bg-[#222222] text-white shadow-md'
                  : 'text-[#888888] hover:bg-gray-100'
              }`}
              title="Publishing Tools"
            >
              <Wrench size={20} />
            </button>
          </nav>
        </div>
        <div className="flex flex-col items-center gap-4 w-full pt-4">
          <button
            onClick={logOut}
            className="w-12 h-12 rounded-full text-[#888888] hover:bg-gray-100 flex items-center justify-center transition-colors"
            title="Sign Out"
          >
            <LogOut size={20} />
          </button>
          <img
            src={user?.photoURL || "https://api.dicebear.com/7.x/avataaars/svg?seed=Felix"}
            alt={user?.displayName || "User"}
            className="w-10 h-10 rounded-full bg-gray-200 border-2 border-white shadow-sm object-cover"
            referrerPolicy="no-referrer"
          />
        </div>
      </aside>

      {/* Mobile Bottom Nav */}
      <nav className="md:hidden fixed bottom-0 left-0 right-0 h-[80px] bg-white border-t border-gray-200 flex justify-around items-center px-2 z-50 shadow-[0_-4px_20px_rgba(0,0,0,0.05)]">
        {navItems.map((item, index) => (
          <NavLink
            key={index}
            to={item.path}
            end={item.end}
            className={({ isActive }) =>
              `flex flex-col items-center justify-center w-16 h-16 rounded-xl transition-all duration-200 ${
                isActive 
                  ? 'text-[#222222]' 
                  : 'text-[#888888] hover:text-[#222222]'
              }`
            }
          >
            <item.icon size={24} className="mb-1" />
            <span className="text-[10px] font-medium">{item.label}</span>
          </NavLink>
        ))}
        <button
          onClick={goToWorkspace}
          className={`flex flex-col items-center justify-center w-16 h-16 rounded-xl transition-all duration-200 ${
            onWorkspace ? 'text-[#222222]' : 'text-[#888888] hover:text-[#222222]'
          }`}
        >
          <BookOpen size={24} className="mb-1" />
          <span className="text-[10px] font-medium">Workspace</span>
        </button>
        <button
          onClick={goToAssembly}
          className={`flex flex-col items-center justify-center w-16 h-16 rounded-xl transition-all duration-200 ${
            onAssembly ? 'text-[#222222]' : 'text-[#888888] hover:text-[#222222]'
          }`}
        >
          <Library size={24} className="mb-1" />
          <span className="text-[10px] font-medium">Assembly</span>
        </button>
        <button
          onClick={goToPublishing}
          className={`flex flex-col items-center justify-center w-16 h-16 rounded-xl transition-all duration-200 ${
            onPublishing ? 'text-[#222222]' : 'text-[#888888] hover:text-[#222222]'
          }`}
        >
          <Wrench size={24} className="mb-1" />
          <span className="text-[10px] font-medium">Publish</span>
        </button>
        <button
          onClick={logOut}
          className="flex flex-col items-center justify-center w-16 h-16 rounded-xl text-[#888888] hover:text-[#222222] transition-all duration-200"
        >
          <LogOut size={24} className="mb-1" />
          <span className="text-[10px] font-medium">Logout</span>
        </button>
      </nav>
    </>
  );
}
