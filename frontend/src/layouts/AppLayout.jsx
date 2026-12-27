import React, { useState } from 'react';
import { Outlet } from 'react-router-dom';
import Navbar from '../components/common/Navbar';
import Sidebar from '../components/common/Sidebar';
import Footer from '../components/common/Footer';

/**
 * AppLayout Component
 * Primary application shell layout combining Navbar, Sidebar, Main Content, and Footer.
 * Supports both children prop and React Router <Outlet /> for nested route rendering.
 *
 * @param {Object} props
 * @param {React.ReactNode} [props.children] - Optional child node(s)
 */
const AppLayout = ({ children }) => {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarWidth, setSidebarWidth] = useState(250);

  const handleSidebarWidthChange = (width) => {
    setSidebarWidth(width);
  };

  return (
    <div style={{ backgroundColor: 'var(--app-bg)', height: '100vh', overflow: 'hidden' }}>
      {/* Top Navigation Bar - Fixed */}
      <Navbar onToggleSidebar={() => setSidebarOpen((prev) => !prev)} />

      {/* Sidebar - Fixed */}
      <Sidebar 
        isOpen={sidebarOpen} 
        onClose={() => setSidebarOpen(false)} 
        onWidthChange={handleSidebarWidthChange}
      />

      {/* Main column: scrollable page content with the footer fixed below it */}
      <div
        className="app-main-column d-flex flex-column"
        style={{ 
          '--sidebar-width': `${sidebarWidth}px`,
          marginTop: '56px',
          height: 'calc(100vh - 56px)',
          transition: 'margin-left 0.3s ease-in-out'
        }}
      >
        <main className="flex-grow-1 p-3 p-md-4 overflow-auto" style={{ minHeight: 0 }}>
          {children ? children : <Outlet />}
        </main>

        <Footer />
      </div>
    </div>
  );
};

export default AppLayout;
